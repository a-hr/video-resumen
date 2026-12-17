"""Plano de ciudad: lector de teselas, qué cuadros se piden, dibujo y qué pasa sin red."""

import gzip
import json
import os
import re
from pathlib import Path

import numpy as np
import pytest

from resumen.album.maps import tiles
from resumen.album.maps.cityplan import zoom_for
from resumen.album.maps.element import map_element
from resumen.album.maps.mvt import _kind, read_tile
from resumen.album.maps.tiles import tile_lonlat, tiles_in
from resumen.album.texts.typesetter import Typesetter
from resumen.core import paths
from resumen.core.config import load_config

CFG = load_config()["album"]["maps"]


# --- una tesela de mentira ---------------------------------------------------------------


def vi(n):
    out = b""
    while True:
        out += bytes([n & 0x7F | (0x80 if n > 0x7F else 0)])
        n >>= 7
        if not n:
            return out


def msg(n, data):
    return vi(n << 3 | 2) + vi(len(data)) + data


def figure(shape, tags, *parts):
    cmds, x, y = [], 0, 0
    z = lambda d: (d << 1) ^ (d >> 31)  # noqa: E731
    for p in parts:
        for i, (px, py) in enumerate(p):
            cmds += [1 | 1 << 3] if i == 0 else [2 | (len(p) - 1) << 3] if i == 1 else []
            cmds += [z(px - x), z(py - y)]
            x, y = px, py
        cmds += [7 | 1 << 3] if shape == 3 else []
    return msg(2, msg(2, b"".join(map(vi, tags))) + vi(3 << 3) + vi(shape) + msg(4, b"".join(map(vi, cmds))))


def layer(name, values, *figures):
    """Con dos claves: `class` (0) y `brunnel` (1)."""
    return msg(
        3,
        msg(1, name.encode())
        + b"".join(figures)
        + msg(3, b"class")
        + msg(3, b"brunnel")
        + b"".join(msg(4, msg(1, v.encode())) for v in values)
        + vi(5 << 3)
        + vi(100)
        + vi(15 << 3)
        + vi(2),
    )


SQUARE = [(0, 0), (100, 0), (100, 40), (0, 40)]
TILE = (
    layer("water", ["ocean"], figure(3, [0, 0], SQUARE, [(10, 10), (10, 20), (20, 20), (20, 10)]))
    + layer("landcover", ["grass", "farmland"], figure(3, [0, 0], SQUARE), figure(3, [0, 1], SQUARE))
    + layer(
        "transportation",
        ["minor", "tunnel", "primary", "rail"],
        figure(2, [0, 0], [(0, 50), (50, 50), (100, 50)], [(0, 60), (100, 60)]),
        figure(2, [0, 2, 1, 1], [(0, 70), (100, 70)]),
        figure(2, [0, 2], [(50, 0), (50, 100)]),
        figure(2, [0, 3], [(0, 0), (100, 100)]),
    )
    + layer("building", ["x"], figure(3, [0, 0], SQUARE))
)


@pytest.fixture
def served(monkeypatch, tmp_path):
    """Red de mentira: todas las teselas son `TILE`. Devuelve las direcciones pedidas."""
    asked = []

    def get(url, timeout):
        asked.append(url)
        return (
            json.dumps({"tiles": ["https://x/{z}/{x}/{y}.pbf"]}).encode()
            if url == CFG["city"]["source"]
            else gzip.compress(TILE)
        )

    monkeypatch.setattr(tiles, "_get", get)
    monkeypatch.setattr(paths, "GEO", tmp_path / "geo")
    return asked


def test_reads_only_what_is_drawn():
    got = read_tile(gzip.compress(TILE))
    assert {k: len(v) for k, v in got.items() if v} == {"water": 2, "green": 1, "minor": 2, "primary": 1}
    assert got["water"][0].tolist() == [[0, 0], [1, 0], [1, 0.4], [0, 0.4]]
    assert got["minor"][0].tolist() == [[0, 0.5], [0.5, 0.5], [1, 0.5]]


def test_tiles_cover_the_window_and_nothing_else():
    z, x, y = tiles_in((11.251, 43.771, 11.251, 43.771), 14)[0]
    corner = tile_lonlat(np.array([[0.0, 1.0], [1.0, 0.0]]), z, x, y)
    assert corner[0][0] <= 11.251 <= corner[1][0] and corner[0][1] <= 43.771 <= corner[1][1]
    assert tiles_in((corner[0][0] + 1e-6, corner[0][1] + 1e-6, corner[1][0] - 1e-6, corner[1][1] - 1e-6), 14) == [
        (z, x, y)
    ]


def test_closer_maps_ask_for_more_detail():
    zooms = [zoom_for(s, CFG["city"]) for s in (0.5, 2, 10, 43, 150)]
    assert zooms == sorted(zooms) and zooms[0] == 0 and zooms[-1] == 14


@pytest.fixture(scope="module")
def typesetter():
    acfg = load_config()["album"]
    return Typesetter(acfg["style"], 1.0, acfg["texts"])


def test_pedestrian_streets_are_streets():
    kind = lambda **t: _kind("transportation", t)  # noqa: E731
    assert kind(**{"class": "path", "subclass": "pedestrian"}) == "minor"
    assert kind(**{"class": "path", "subclass": "footway"}) == "path"


def stops(*at):
    return [{"lat": a, "lon": o, "label": f"Sitio {i}"} for i, (a, o) in enumerate(at)]


def element(ts, folder, **kw):
    return map_element(
        ts,
        "m",
        [4],
        (18, 155, 260, 121),
        stops((43.77, 11.25), (43.78, 11.26)),
        {**CFG, **kw},
        city_dir=folder,
        panel=(-3, 155, 306, 148),
    )


def test_map_with_its_city(served, tmp_path, typesetter):
    el = element(typesetter, tmp_path / "m")
    assert el["base"]["rect"] == (-3, 155, 306, 148) and el["halo_mm"] > 0 and not el["land"]
    doc = json.loads((tmp_path / "m").glob("*.json").__next__().read_text(encoding="utf-8"))
    assert [("fill" in la, la.get("width")) for la in doc["layers"]][:2] == [(True, None), (True, None)]
    svg = next((tmp_path / "m").glob("*.svg")).read_text(encoding="utf-8")
    assert svg.count("<path") == len(doc["layers"]) == 4 and re.search(r'viewBox="0 0 306 148"', svg)
    for la in doc["layers"]:  # las zonas, recortadas a la caja (más el grosor)
        if "fill" in la:
            p = np.array([q for path in la["paths"] for q in path])
            assert p.min() >= -2 and p[:, 0].max() <= 308 and p[:, 1].max() <= 150
    n = len(served)
    assert element(typesetter, tmp_path / "m") == el and len(served) == n  # la segunda vez, de la caché
    other = element(typesetter, tmp_path / "m", city={**CFG["city"], "water": "#123456"})
    assert other["base"]["svg"] != el["base"]["svg"] and len(served) == n  # otro estilo: otro dibujo, mismos datos


def test_drawings_in_use_are_never_pruned(served, tmp_path, typesetter):
    """El plano de un capítulo que no cambia sigue ahí aunque otro se redibuje muchas veces."""

    def draw(color):
        city = {**CFG["city"], "water": color}
        return paths.absolute(element(typesetter, tmp_path / "m", city=city, city_keep=3)["base"]["data"])

    used = draw("#000000")
    for k in range(6):
        os.utime(used, (1, 1))  # dibujado hace mucho…
        os.utime(used.with_suffix(".svg"), (1, 1))
        assert draw("#000000") == used  # …pero en uso
        new = draw(f"#00000{k + 1}")
        assert all(p.with_suffix(ext).exists() for p in (used, new) for ext in (".json", ".svg"))
    assert len(list((tmp_path / "m").glob("*.json"))) == 3


def test_an_interrupted_drawing_is_made_again(served, tmp_path, typesetter, monkeypatch):
    whole = Path.write_text

    def killed(self, data, **kwargs):
        whole(self, data[:20] if ".json" in self.name else data, **kwargs)
        if ".json" in self.name:
            raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", killed)
        with pytest.raises(KeyboardInterrupt):
            element(typesetter, tmp_path / "m")
    data = paths.absolute(element(typesetter, tmp_path / "m")["base"]["data"])
    assert json.loads(data.read_text(encoding="utf-8"))["layers"]


def test_requests_say_nothing_but_the_tile(served, tmp_path, typesetter):
    element(typesetter, tmp_path / "m")
    assert all(re.fullmatch(r"https://x/14/\d+/\d+\.pbf", u) for u in served if u != CFG["city"]["source"])


def test_without_network_the_map_is_still_there(monkeypatch, tmp_path, typesetter):
    asked = []
    monkeypatch.setattr(paths, "GEO", tmp_path / "geo")
    monkeypatch.setattr(
        tiles, "_get", lambda url, timeout: asked.append(url) or (_ for _ in ()).throw(OSError("sin red"))
    )
    for _ in range(2):
        el = element(typesetter, tmp_path / "m")
        assert el["base"] is None and el["halo_mm"] == 0 and len(el["points"]) == 2
    assert len(asked) == 1  # no se insiste en cada edición


def test_switched_off(served, tmp_path, typesetter):
    assert element(typesetter, tmp_path / "m", city={**CFG["city"], "enabled": False})["base"] is None and not served
