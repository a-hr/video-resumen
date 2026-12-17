"""Lo común a todos los tests: sin red, y viajes inventados en carpetas temporales.

`trip` es lo mínimo para probar la selección y el vídeo (JSON escritos a mano); `ready_trip` pasa por la
app entera, álbum incluido. Los de verdad de este equipo, solo en los tests `local`.
"""

from __future__ import annotations

import json
import shutil
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from support import trip as made

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.jsonio import write_json
from resumen.core.tools import tool

TOOLS = ("ffmpeg", "exiftool")


ALBUM_FILES = ("assets.json", "analysis.json", "album_features.json", "story.json", "album.json")


def prepared_folders() -> list[str]:
    """Las carpetas de este equipo que ya tienen un álbum hecho."""
    if not paths.SAMPLES.is_dir():
        return []
    names = (p.name for p in paths.SAMPLES.iterdir())
    return sorted(n for n in names if all((paths.CACHE / n / f).exists() for f in ALBUM_FILES))


def pytest_configure(config):
    for name in TOOLS:
        config.addinivalue_line("markers", f"{name}: necesita {name}; sin él se salta")


def pytest_collection_modifyitems(items):
    for name in TOOLS:
        try:
            tool(name)
        except UserError:
            for item in items:
                if name in item.keywords:
                    item.add_marker(pytest.mark.skip(reason=f"falta {name}"))
    if not prepared_folders():
        for item in items:
            if "local" in item.keywords:
                item.add_marker(pytest.mark.skip(reason="no hay ningún álbum hecho en este equipo"))


@pytest.fixture(scope="session", autouse=True)
def no_network():
    """Ningún test sale a internet: los que prueban descargas ponen su propia respuesta."""

    def refuse(*args, **kwargs):
        raise OSError("sin red en los tests")

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(urllib.request, "urlopen", refuse)
        yield


@pytest.fixture(autouse=True)
def no_map_downloads(monkeypatch):
    """Ningún test pide planos de ciudad a la red: los que los necesitan ponen su propio `_get`."""
    from resumen.album.maps import tiles

    def refuse(url, timeout):
        raise OSError("sin red en los tests")

    monkeypatch.setattr(tiles, "_get", refuse)
    monkeypatch.setattr(tiles, "_failed_at", float("-inf"))


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Todas las carpetas de datos, vacías y temporales: nada toca las del usuario."""
    cache = tmp_path / "cache"
    places = {
        "SAMPLES": tmp_path / "samples",
        "MUSIC": tmp_path / "music",
        "OUTPUT": tmp_path / "output",
        "CACHE": cache,
        "DERIVED": cache / "derived",
        "MODELS": cache / "models",
        "GEO": cache / "geo",
    }
    for name, path in places.items():
        monkeypatch.setattr(paths, name, path)
    for name in ("SAMPLES", "MUSIC", "DERIVED"):
        places[name].mkdir(parents=True)
    return tmp_path


N_PHOTOS = 16


@pytest.fixture
def trip(workspace):
    """Un viaje inventado de dos días, ya ingerido y analizado. Devuelve la carpeta."""
    folder = paths.SAMPLES / "Viaje"
    folder.mkdir()
    rng = np.random.default_rng(7)
    t0 = datetime(2025, 5, 10, 9, 0, tzinfo=timezone(timedelta(hours=2)))
    assets, feats = [], {}
    for k in range(N_PHOTOS):
        i, key = f"FOTO_{k:02d}", f"{k:016x}"
        size = (300, 400) if k % 4 else (400, 300)
        image = Image.fromarray(rng.integers(0, 255, (size[1] // 20, size[0] // 20, 3), np.uint8)).resize(size)
        files = {"work": paths.DERIVED / f"{key}_w.jpg", "thumb": paths.DERIVED / f"{key}_t.jpg"}
        for f in files.values():
            image.save(f)
        shutil.copy(files["work"], folder / f"{i}.JPG")
        taken = t0 + timedelta(days=k // 8, minutes=25 * (k % 8))
        assets.append(
            {
                "id": i,
                "kind": "photo",
                "image": paths.rel(folder / f"{i}.JPG"),
                "video": None,
                "key": key,
                "video_key": None,
                "format": "JPEG",
                "taken_at": taken.isoformat(),
                "ts": taken.timestamp(),
                "undated": False,
                "gps": None,
                "camera": "Marca Modelo",
                "place": {"city": "Lisbon", "region": "Lisbon", "country": "PT"},
                **{name: paths.rel(f) for name, f in files.items()},
                "width": size[0],
                "height": size[1],
            }
        )
        feats[i] = {
            "quality": {
                "blur_crete_best": 0.2 + 0.002 * k,
                "brightness": 0.5,
                "dark_frac": 0.0,
                "bright_frac": 0.0,
                "phash": f"{int(rng.integers(1 << 62)):016x}",
            },
            "faces": [[0.4, 0.3, 0.1, 0.1, 0.9]] if k % 3 == 0 else [],
            "clip": {
                "junk_prob": 0.01,
                "junk_top": "a photo of a map",
                "accidental_prob": 0.0,
                "aesthetic_zs": 0.01 * (k % 5),
                "aesthetic_laion": 5 + 0.1 * (k % 7),
                "scene": {"sea": 0.8 if k % 5 == 0 else 0.1, "group": 0.6 if k % 3 == 0 else 0.0},
            },
        }
    embs = rng.normal(size=(N_PHOTOS, 64)).astype(np.float32)
    cache = paths.CACHE / folder.name
    write_json(cache / "assets.json", {"folder": "samples/Viaje", "name": "Viaje", "assets": assets, "ignored": []})
    write_json(cache / "analysis.json", {"folder": "samples/Viaje", "features": feats})
    np.savez(
        cache / "embeddings.npz",
        ids=np.array([a["id"] for a in assets]),
        emb=embs / np.linalg.norm(embs, axis=1, keepdims=True),
    )
    return folder


@pytest.fixture(scope="session")
def trip_originals(tmp_path_factory, no_network):
    """El viaje inventado de `support.trip`, hecho una vez. No se toca: cada test usa una copia."""
    root = tmp_path_factory.mktemp("viaje")
    with pytest.MonkeyPatch.context() as mp:
        made.use_folders(mp, root, root)
        made.build(root)
    return root


@pytest.fixture
def ready_trip(trip_originals, tmp_path, monkeypatch) -> made.Trip:
    """Un viaje inventado, analizado y con su álbum, con una caché propia que se puede cambiar."""
    made.use_folders(monkeypatch, tmp_path, trip_originals)
    shutil.copytree(trip_originals / "cache", tmp_path / "cache")
    ready = made.has_ffmpeg()
    return made.Trip(
        name=made.NAME,
        folder=paths.SAMPLES / made.NAME,
        cache=paths.CACHE / made.NAME,
        live="IMG_0004" if ready else None,
        song="local:Bombo.wav" if ready else None,
    )


@pytest.fixture
def real_cache() -> Path:
    """La caché (solo para leer) del viaje de verdad con más fotos, para tests `local`."""

    def photos(name: str) -> int:
        return len(json.loads((paths.CACHE / name / "story.json").read_text(encoding="utf-8"))["items"])

    return paths.CACHE / max(prepared_folders(), key=photos)


@pytest.fixture
def local_trip(tmp_path, monkeypatch) -> str:
    """Un viaje de verdad de este equipo, sobre una copia de su caché (solo para tests `local`)."""
    name, real = prepared_folders()[0], paths.CACHE
    (tmp_path / name).mkdir()
    for p in (real / name).iterdir():
        if p.suffix in (".json", ".npz") and p.name != "album_overrides.json":
            shutil.copy(p, tmp_path / name / p.name)
    shutil.copy(real / "features.sqlite", tmp_path)
    monkeypatch.setattr(paths, "CACHE", tmp_path)
    return name
