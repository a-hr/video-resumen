"""Rutas de las canciones: listar, subir, información y preescucha."""

import pytest
from support import trip as T
from support.client import client

from resumen.core import paths


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CACHE", tmp_path / "cache")
    return tmp_path / "cache" / "uploads"


def upload(path, name=None):
    return client.post("/api/music/upload", files={"file": (name or path.name, path.read_bytes(), "audio/wav")})


def leftovers(uploads):
    return [p for p in uploads.rglob("*") if p.is_file()]


def test_no_music_folder_is_not_an_error(uploads, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MUSIC", tmp_path / "music")
    assert client.get("/api/music").json() == {"local": [], "uploads": []}


@pytest.mark.ffmpeg
def test_upload_rejects_short_song_with_spanish_message(uploads, tmp_path):
    T.make_song(tmp_path / "corta.wav", seconds=4)
    r = upload(tmp_path / "corta.wav")
    assert r.status_code == 400 and "mínimo" in r.json()["detail"]
    assert not leftovers(uploads)


def test_upload_rejects_wrong_format(uploads, tmp_path):
    (tmp_path / "notas.txt").write_text("hola", encoding="utf-8")
    r = upload(tmp_path / "notas.txt")
    assert r.status_code == 400 and "Formato no admitido" in r.json()["detail"]
    assert not leftovers(uploads)


def test_upload_stops_at_the_size_limit(uploads, tmp_path, monkeypatch):
    from resumen.core.config import load_config

    monkeypatch.setitem(load_config()["music"], "max_upload_mb", 1)
    (tmp_path / "grande.wav").write_bytes(b"0" * 3_000_000)
    r = upload(tmp_path / "grande.wav")
    assert r.status_code == 400 and "1 MB" in r.json()["detail"]
    assert not leftovers(uploads)


@pytest.mark.ffmpeg
def test_upload_listen_and_info(uploads, tmp_path):
    T.make_song(tmp_path / "Canción.wav")
    song = upload(tmp_path / "Canción.wav").json()
    assert song["title"] == "Canción" and song["tempo"] == pytest.approx(120, rel=0.03)
    assert client.get("/api/music").json()["uploads"][0]["id"] == song["id"]
    assert client.get("/api/music/info", params={"id": song["id"]}).json()["intro_end"] == song["intro_end"]
    heard = client.get("/api/music/audio", params={"id": song["id"]})
    assert heard.headers["content-type"] == "audio/wav" and heard.content[:4] == b"RIFF"


@pytest.mark.parametrize(
    ("song", "status"),
    [
        ("upload:0000000000000000", 404),
        ("upload:../Roma/assets", 400),
        ("local:../config.yaml", 400),
        ("catalog:1", 400),
        ("", 400),
    ],
)
def test_unknown_or_odd_songs(uploads, song, status):
    for what in ("audio", "info"):
        assert client.get(f"/api/music/{what}", params={"id": song}).status_code == status


def test_missing_tool_is_explained(uploads, monkeypatch):
    from resumen.core.errors import UserError

    def missing(name):
        raise UserError(f"Falta «{name}».")

    monkeypatch.setattr("resumen.video.music.validate.tool", missing)
    uploads.mkdir(parents=True)
    r = client.post("/api/music/upload", files={"file": ("a.mp3", b"0" * 100, "audio/mpeg")})
    assert r.status_code == 400 and r.json()["detail"] == "Falta «ffprobe»."
