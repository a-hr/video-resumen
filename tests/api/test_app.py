"""Lo que envuelve a las rutas: quién puede pedir, primer arranque, ficheros, trabajos y la web."""

import mimetypes
import os

import pytest
from fastapi.testclient import TestClient
from support.client import client

from resumen.api.app import create_app, dev_app
from resumen.core import paths


@pytest.mark.parametrize("host", ["evil.com", "192.168.1.20:8000", "127.0.0.1.evil.com"])
def test_other_hosts_are_rejected(host):
    assert client.get("/api/config", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize("origin", ["https://evil.com", "null", "http://127.0.0.1.evil.com"])
def test_other_web_pages_cannot_start_anything(origin):
    assert client.post("/api/folders/x/analyze", headers={"Origin": origin}).status_code == 403
    assert client.post("/api/music/upload", headers={"Origin": origin}).status_code == 403
    assert client.put("/api/album/x/edits", headers={"Origin": origin}).status_code == 403


@pytest.mark.parametrize("origin", ["http://127.0.0.1:5173", "http://localhost:8000"])
def test_the_own_web_can(origin, ready_trip):
    assert client.post("/api/folders/no-existe/analyze", headers={"Origin": origin}).status_code == 404
    assert client.get("/api/config", headers={"Host": "localhost:8000"}).status_code == 200


def test_first_run_creates_the_user_folders_and_then_leaves_them_alone(tmp_path, monkeypatch):
    for name in ("SAMPLES", "MUSIC", "CACHE", "OUTPUT"):
        monkeypatch.setattr(paths, name, tmp_path / name.lower())
    with TestClient(create_app()):
        assert all((tmp_path / n).is_dir() for n in ("samples", "music", "cache", "output"))
    (tmp_path / "samples" / "Viaje").mkdir()
    os.utime(tmp_path / "samples", (1, 1))
    with TestClient(create_app()) as c:
        assert [f["name"] for f in c.get("/api/folders").json()] == ["Viaje"]
    assert (tmp_path / "samples").stat().st_mtime == 1


def test_derived_files_only_by_strict_name(ready_trip):
    assert client.get("/api/derived/..%2Fconfig.yaml").status_code in (400, 404)
    assert client.get("/api/derived/abc.jpg").status_code == 400
    assert client.get("/api/derived/0123456789abcdef_t.jpg%0A").status_code == 400
    assert client.get("/api/derived/0123456789abcdef_t.jpg").status_code == 404


def test_unknown_job():
    assert client.get("/api/jobs/nada").status_code == 404
    assert client.get("/api/jobs/nada/events").status_code == 404


def test_job_events_end_with_the_job(ready_trip):
    job = client.post(f"/api/folders/{ready_trip.name}/analyze").json()
    with client.stream("GET", f"/api/jobs/{job['id']}/events") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        events = [line for line in r.iter_lines() if line.startswith("data: ")]
    assert '"status": "done"' in events[-1]


def test_the_web_goes_after_the_api(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<title>web</title>", encoding="utf-8")
    monkeypatch.setattr(paths, "WEB", tmp_path)
    c = TestClient(create_app())
    page = c.get("/")
    assert "web" in page.text and page.headers["cache-control"] == "no-cache"
    assert c.get("/api/config").json()["templates"]
    assert TestClient(dev_app()).get("/").status_code == 404


def test_scripts_are_served_as_such_whatever_windows_says(tmp_path, monkeypatch):
    """En Windows los tipos salen del registro: con «.js» como texto, la web se queda en blanco."""
    (tmp_path / "app.js").write_text("export {}", encoding="utf-8")
    monkeypatch.setattr(paths, "WEB", tmp_path)
    before = mimetypes.guess_type("app.js")[0]
    mimetypes.add_type("text/plain", ".js")
    try:
        served = TestClient(create_app()).get("/app.js").headers["content-type"]
    finally:
        mimetypes.add_type(before, ".js")
    assert served.startswith("text/javascript")
