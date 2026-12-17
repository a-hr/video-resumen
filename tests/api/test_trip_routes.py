"""Añadir un viaje desde la web, y que su nombre llegue al vídeo y al álbum."""

import shutil
import sys
import time
from urllib.parse import quote, unquote, urlsplit

import pytest
from fastapi.testclient import TestClient
from support.client import client, wait

from resumen.api.album_payloads import _pdf
from resumen.api.app import create_app
from resumen.core import folder_dialog, paths

CHOOSE = "/api/trips/folder-choice"


def answer(code: str):
    """Pregunta, como la web, hasta que la ventana se cierra."""
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        r = client.get(f"{CHOOSE}/{code}")
        if r.status_code != 200 or r.json()["status"] != "open":
            return r
        time.sleep(0.02)
    raise AssertionError("la ventana no se cierra")


@pytest.fixture
def window(monkeypatch):
    """Lo que el usuario elige en la ventana del sistema, que aquí es un programa de Python."""

    def choose(folder):
        code = f"import sys; sys.stdout.buffer.write({str(folder or '').encode()!r})"
        monkeypatch.setattr(folder_dialog, "command", lambda prompt: [sys.executable, "-c", code])
        return answer(client.post(CHOOSE).json()["code"])

    return choose


def add(window, folder, name: str) -> str:
    r = client.post("/api/trips", json={"code": window(folder).json()["code"], "name": name})
    assert r.status_code == 200, r.text
    return r.json()["name"]


def test_cancelling_the_window(window):
    r = window(None)
    assert r.status_code == 200 and r.json() == {"status": "cancelled"}


def test_closing_the_web_dialog_or_the_app_closes_the_window(monkeypatch, workspace):
    monkeypatch.setattr(folder_dialog, "command", lambda prompt: [sys.executable, "-c", "import time; time.sleep(60)"])
    code = client.post(CHOOSE).json()["code"]
    assert client.get(f"{CHOOSE}/{code}").json() == {"status": "open"}
    client.delete(f"{CHOOSE}/otro")
    assert client.get(f"{CHOOSE}/{code}").json() == {"status": "open"}
    client.delete(f"{CHOOSE}/{code}")
    assert answer(code).json() == {"status": "cancelled"}
    with TestClient(create_app()) as c:
        code = c.post(CHOOSE).json()["code"]
    assert answer(code).json() == {"status": "cancelled"}


def test_only_a_folder_that_was_just_chosen_can_be_added(ready_trip, window, tmp_path):
    r = client.post("/api/trips", json={"code": str(tmp_path), "name": "Oporto"})
    assert r.status_code == 400 and "Vuelve a elegir" in r.json()["detail"]
    old = window(ready_trip.folder).json()["code"]
    window(ready_trip.folder)
    assert client.post("/api/trips", json={"code": old, "name": "Oporto"}).status_code == 400


def test_cancelling_a_second_window_keeps_the_folder_that_was_chosen(ready_trip, window, tmp_path):
    code = window(ready_trip.folder).json()["code"]
    assert window(None).json()["status"] == "cancelled"
    (tmp_path / "Vacía").mkdir()
    assert window(tmp_path / "Vacía").status_code == 400
    assert client.post("/api/trips", json={"code": code, "name": "Oporto"}).status_code == 200


def test_links_work_whatever_the_name_of_the_trip():
    name = "¡Qué bien! #1 100%"
    pdf = {"fresh": True, "checks": [], "spine_mm": None, "files": [{"name": f"{name}_album.pdf"}]}
    url = urlsplit(_pdf(pdf, name)["files"][0]["url"])
    assert not url.fragment and unquote(url.path) == f"/api/album/{name}/files/{name}_album.pdf"


def test_other_web_pages_cannot_open_the_window(window):
    assert client.post(CHOOSE, headers={"Origin": "https://evil.com"}).status_code == 403


def test_a_folder_without_photos_is_rejected_when_chosen(window, tmp_path):
    (tmp_path / "Vacía").mkdir()
    r = window(tmp_path / "Vacía")
    assert r.status_code == 400 and "no hay fotos" in r.json()["detail"]


def test_a_trip_outside_samples_goes_through_the_whole_app(ready_trip, window, tmp_path):
    folder = tmp_path / "disco" / "DCIM"
    shutil.copytree(ready_trip.folder, folder)  # con sus fechas: las medidas ya hechas no valen, son otras rutas
    chosen = window(folder).json()
    assert chosen["folder"] == "DCIM" and chosen["photos"] == 18 and chosen["trip"] is None
    name = add(window, folder, "Otoño: con Ana")
    assert name == "Otoño con Ana"
    listed = next(f for f in client.get("/api/folders").json() if f["name"] == name)
    assert listed["title"] == "Otoño: con Ana" and not listed["analyzed"]
    r = client.get(f"/api/folders/{quote(name)}/selection")
    assert r.status_code == 404 and "analizada" in r.json()["detail"]


def test_the_name_of_the_trip_is_the_title_of_the_album(ready_trip, window):
    url = f"/api/album/{quote(ready_trip.name)}"
    assert client.get(url).json()["album"]["title"] != "Escapada con Ana"
    assert window(ready_trip.folder).json()["trip"] == ready_trip.name, "la de samples/ ya estaba en la lista"
    assert add(window, ready_trip.folder, "Escapada con Ana") == ready_trip.name
    assert window(ready_trip.folder).json()["trip"] == "Escapada con Ana"
    state = client.get(url).json()
    assert state["album"]["title"] == "Escapada con Ana" and state["folder"] == ready_trip.name
    # Lo que se escribe en el propio álbum sigue mandando
    ops = [{"op": "text", "key": "title", "value": "Otoño"}]
    assert client.post(f"{url}/edit", json={"ops": ops}).json()["album"]["title"] == "Otoño"
    assert client.get(url).json()["album"]["title"] == "Otoño"


@pytest.mark.ffmpeg
def test_the_name_of_the_trip_is_the_title_of_the_video(ready_trip, window):
    add(window, ready_trip.folder, "Escapada con Ana")
    url = f"/api/folders/{quote(ready_trip.name)}/timeline"
    settings = {"music": ready_trip.song, "duration": "30", "template": "vacaciones", "format": "vertical"}
    assert client.post(url, json=settings).status_code == 200
    title = client.get(url).json()["timeline"]["texts"][0]
    assert title["text"] == "Escapada con Ana" and "octubre" in title["subtitle"]


def test_jobs_and_files_go_by_the_key(ready_trip, window, tmp_path, monkeypatch):
    folder = tmp_path / "disco" / "DCIM"
    shutil.copytree(ready_trip.folder, folder)
    name = add(window, folder, "Otoño con Ana")
    monkeypatch.setattr("resumen.photos.analyze.pipeline.run_analyze", lambda *a: None)
    monkeypatch.setattr("resumen.photos.select.pipeline.run_select", lambda *a: None)
    job = client.post(f"/api/folders/{quote(name)}/analyze").json()
    assert job["folder"] == name
    done = wait(job)
    assert done["status"] == "done", done["error"]
    assert (paths.CACHE / name / "assets.json").exists() and not (paths.CACHE / "DCIM").exists()
    paths.OUTPUT.mkdir(exist_ok=True)
    (paths.OUTPUT / f"{name}_vacaciones_vertical.mp4").write_bytes(b"x")
    listed = next(f for f in client.get("/api/folders").json() if f["name"] == name)
    assert listed["videos"] == [f"{name}_vacaciones_vertical.mp4"]
