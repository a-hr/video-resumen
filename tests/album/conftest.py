import pytest
from support.demo_album import make_album

from resumen.core import paths


@pytest.fixture
def book_dir(tmp_path, monkeypatch):
    """Caché de la carpeta inventada «samples/X», vacía y aparte de la de verdad."""
    monkeypatch.setattr(paths, "CACHE", tmp_path)
    monkeypatch.setattr(paths, "GEO", tmp_path / "geo")
    folder = tmp_path / "X"
    folder.mkdir()
    return folder


@pytest.fixture
def derived(tmp_path):
    """Imágenes de trabajo falsas (solo importa que existan) en tmp/derived/."""
    d = tmp_path / "derived"
    d.mkdir()
    for k in ("a", "b", "c", "d", "e"):
        (d / f"{k}_w.jpg").write_bytes(b"jpeg")
    return d


@pytest.fixture
def album(derived):
    return make_album(derived)
