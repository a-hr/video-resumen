"""Costa de los mapas: lectura del shapefile, recorte y simplificado (puro, sin red)."""

import struct

import numpy as np
import pytest

from resumen.album.maps import coast
from resumen.album.maps.coast import Land, ensure_land, land_shapes, load_land, read_shp
from resumen.album.maps.geometry import clip_ring, ring_area, thin
from resumen.album.maps.projection import MapPlace, project, projection_of

SQUARE = np.array([[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], float)


def shp(*polygons):
    out = b"\0" * 100
    for k, rings in enumerate(polygons):
        pts = np.concatenate(rings)
        starts = np.cumsum([0, *(len(r) for r in rings[:-1])])
        rec = (
            struct.pack("<i4d2i", 5, 0, 0, 0, 0, len(rings), len(pts))
            + struct.pack(f"<{len(rings)}i", *starts)
            + pts.astype("<f8").tobytes()
        )
        out += struct.pack(">2i", k + 1, len(rec) // 2) + rec
    return out


def test_read_shp_gives_every_ring():
    rings = read_shp(shp([SQUARE, SQUARE / 2 + 1], [SQUARE + 20]))
    assert [len(r) for r in rings] == [5, 5, 5] and np.allclose(rings[2], SQUARE + 20)


@pytest.mark.parametrize(
    "box,area", [((2, 2, 5, 5), 9), ((5, 5, 20, 20), 25), ((-5, -5, 20, 20), 100), ((11, 0, 12, 5), 0)]
)
def test_clip(box, area):
    got = clip_ring(SQUARE[:-1], box)
    assert (ring_area(got) if len(got) else 0) == pytest.approx(area)
    if len(got):
        assert got[:, 0].min() >= box[0] and got[:, 0].max() <= box[2] and got[:, 1].max() <= box[3]


def test_thin_keeps_corners_and_drops_noise():
    side = np.linspace(0, 10, 50)
    ring = np.concatenate([np.column_stack([side, 0.01 * np.sin(side * 9)]), [[10, 10], [0, 10]]])
    got = thin(ring, 0.05)
    assert len(got) == 4 and ring_area(got) == pytest.approx(100, abs=1)


def test_land_shapes_only_with_sea_in_sight():
    land = Land.of([SQUARE])

    def shapes(box):
        return land_shapes(land, lambda p: p, box, box, tol=0.08, min_area=0.15, max_cover=0.97)

    assert shapes((2, 2, 5, 5)) == []  # todo tierra
    assert shapes((30, 30, 40, 40)) == []  # todo mar
    (ring,) = shapes((5, 5, 20, 20))
    assert sorted(ring) == [(5, 5), (5, 10), (10, 5), (10, 10)]


def test_projection_puts_things_where_the_map_does():
    places = [MapPlace(44.41, 8.93, "Génova", True, 1, 0), MapPlace(45.44, 12.33, "Venecia", True, 1, 1)]
    scale = project(places, 240, 180, 20, 1.0)
    proj = projection_of(places, scale)
    got = proj.to_mm(np.array([[p.lon, p.lat] for p in places]))
    assert np.allclose(got, [[p.x, p.y] for p in places], atol=1e-6)
    lon0, lat0, lon1, lat1 = proj.window((0, 0, 240, 180))
    assert np.allclose(proj.to_mm(np.array([[lon0, lat1], [lon1, lat0]])), [[0, 0], [240, 180]])


def test_without_network_there_is_no_coast(tmp_path, monkeypatch):
    def down(*_):
        raise OSError("sin red")

    monkeypatch.setattr(coast, "download", down)
    said = []
    assert not ensure_land("https://example.invalid", said.append, tmp_path)
    assert load_land(tmp_path) is None and "sin red" in said[-1] and not list(tmp_path.iterdir())
