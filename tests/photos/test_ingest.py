"""Ingesta de carpetas sintéticas: ids, ficheros dañados y carpetas sin fotos."""

import subprocess
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.progress import Reporter
from resumen.core.tools import tool
from resumen.photos.ingest.derive import derive
from resumen.photos.ingest.exif import read_exif
from resumen.photos.ingest.ids import photo_ids
from resumen.photos.ingest.pipeline import _local_time, run_ingest


def test_ids_are_unique_readable_and_stable():
    folder = Path("/fotos")
    images = [folder / p for p in ("IMG_1.HEIC", "IMG_1.JPG", "dia2/IMG_1.JPG", "dia2/IMG_2.JPG", "dia2_IMG_1.JPG")]
    ids = photo_ids(images, folder)
    assert list(ids.values()) == ["IMG_1", "IMG_1.JPG", "dia2_IMG_1.JPG", "IMG_2", "dia2_IMG_1"]
    assert ids == photo_ids(images, folder)


def test_missing_folder_is_explained(workspace):
    with pytest.raises(UserError, match="No existe la carpeta"):
        run_ingest("samples/NoExiste", Reporter())


@pytest.mark.exiftool
def test_folder_without_photos_is_explained(workspace):
    folder = paths.SAMPLES / "Vacía"
    folder.mkdir()
    with pytest.raises(UserError, match="no hay fotos"):
        run_ingest(folder, Reporter())
    (folder / "rota.jpg").write_bytes(b"no soy una foto")
    with pytest.raises(UserError, match="no hay fotos"):
        run_ingest(folder, Reporter())


def test_dates_before_1970_do_not_stop_windows():
    """Una cámara sin reloj pone 1904 o 1970, y ahí Windows no sabe la zona horaria."""

    class OnWindows(datetime):
        def astimezone(self, tz=None):
            raise OSError(22, "Invalid argument")

    assert _local_time(OnWindows(1970, 1, 1)).isoformat() == "1970-01-01T00:00:00+00:00"


@pytest.mark.exiftool
def test_paths_with_accents_and_quotes_have_metadata(tmp_path):
    photo = tmp_path / "Año 'nuevo'" / "café ñandú.jpg"
    photo.parent.mkdir()
    Image.new("RGB", (40, 30)).save(photo)
    assert read_exif([photo])[photo]["ImageWidth"] == 40


@pytest.mark.exiftool
@pytest.mark.ffmpeg
def test_damaged_files_are_ignored_with_a_reason(workspace):
    folder = paths.SAMPLES / "Viaje"
    (folder / "dia2").mkdir(parents=True)
    for k, name in enumerate(("buena.jpg", "viva.jpg", "muda.jpg", "dia2/buena.jpg")):
        Image.new("RGB", (80, 60), (60 * k, 0, 0)).save(folder / name)
    (folder / "rota.jpg").write_bytes((folder / "buena.jpg").read_bytes()[:300])
    (folder / "rota.mov").write_bytes(b"nada")
    (folder / "muda.mov").write_bytes(b"no soy un clip")
    cmd = [tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=s=80x60:d=1", str(folder / "viva.mov")]
    subprocess.run(cmd, check=True)

    doc = run_ingest(folder, Reporter())
    kinds = {a["id"]: a["kind"] for a in doc["assets"]}
    assert kinds == {"buena": "photo", "viva": "live", "muda": "photo", "buena.jpg": "photo"}
    reasons = {Path(i["file"]).name: i["reason"] for i in doc["ignored"]}
    assert "dañada" in reasons["rota.jpg"] and "su foto" in reasons["rota.mov"]
    assert "solo la foto" in reasons["muda.mov"]
    assert doc["stats"]["photos"] == 4 and doc["stats"]["live"] == 1


def test_an_interrupted_derivative_is_made_again(tmp_path, monkeypatch):
    Image.new("RGB", (400, 300), "red").save(tmp_path / "foto.jpg")
    args = [str(tmp_path / f) for f in ("foto.jpg", "t.jpg", "w.jpg")]

    def disk_full(self, data, **kwargs):
        self.write_bytes(data.encode()[:5])
        raise OSError("No space left on device")

    with monkeypatch.context() as m:
        m.setattr(Path, "write_text", disk_full)
        with pytest.raises(OSError, match="space"):
            derive(*args, 100, 200, 90)
    assert derive(*args, 100, 200, 90) == {"width": 400, "height": 300}
