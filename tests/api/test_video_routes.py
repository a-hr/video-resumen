"""Rutas del vídeo: carpetas, análisis, selección, timeline, render y vídeos."""

import threading
import unicodedata
from urllib.parse import quote

import pytest
from support import trip as T
from support.client import client, wait

from resumen.core import paths
from resumen.core.jsonio import read_json, write_json


def settings(ready_trip, **changes):
    return {"music": ready_trip.song, "duration": "30", "template": "vacaciones", "format": "vertical", **changes}


def test_folders_of_a_fresh_clone(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "SAMPLES", tmp_path / "samples")
    assert client.get("/api/folders").json() == []
    (tmp_path / "samples").mkdir()
    assert client.get("/api/folders").json() == []


def test_folders_list(ready_trip):
    [f] = client.get("/api/folders").json()
    assert f["name"] == ready_trip.name and f["photos"] == T.N_PHOTOS
    assert f["analyzed"] and f["has_album"] and f["videos"] == [] and f["job"] is None


def test_listing_creates_nothing(ready_trip, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "CACHE", tmp_path / "vacía")
    [f] = client.get("/api/folders").json()
    assert not f["analyzed"] and not f["has_album"] and not (tmp_path / "vacía").exists()


@pytest.mark.parametrize("name", ["Málaga", "España 2024", "L'Aquila", "Roma, 2024", "A & B", "¡Qué bien! #1 100%"])
def test_any_folder_name_works_however_its_accents_are_stored(name, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "SAMPLES", tmp_path / "samples")
    monkeypatch.setattr(paths, "CACHE", tmp_path / "cache")
    (tmp_path / "samples" / unicodedata.normalize("NFD", name)).mkdir(parents=True)
    for form in ("NFC", "NFD"):
        r = client.get(f"/api/folders/{quote(unicodedata.normalize(form, name), safe='')}/selection")
        assert r.status_code == 404 and r.json()["detail"] == "La carpeta aún no está analizada"


@pytest.mark.parametrize("name", ["..", ".cache", "no-existe", "a/b", "..%2Fmusic", "..%5Cmusic", "%00"])
def test_names_cannot_leave_samples(ready_trip, name):
    # 400: en Windows «..\\music» acaba en «music», que es un nombre reservado
    assert client.get(f"/api/folders/{name}/selection").status_code in (400, 404)


def test_reserved_names_are_explained(ready_trip, tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "SAMPLES", tmp_path / "samples")
    (tmp_path / "samples" / "Music").mkdir(parents=True)
    r = client.post("/api/folders/Music/analyze")
    assert r.status_code == 400 and "no se puede llamar" in r.json()["detail"]


def test_analyze_job_runs_to_completion(ready_trip):
    (ready_trip.cache / "selection.json").unlink()
    assert client.get(f"/api/folders/{ready_trip.name}/selection").status_code == 404
    done = wait(client.post(f"/api/folders/{ready_trip.name}/analyze").json())
    assert done["status"] == "done", done["error"]
    assert done["progress"] == 1.0 and done["log"]
    sel = client.get(f"/api/folders/{ready_trip.name}/selection").json()
    assert sel["folder"] == ready_trip.name and sel["selected"]
    assert all(client.get(it["thumb"]).status_code == 200 for it in sel["items"][:2])


def test_one_job_per_folder(ready_trip, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr("resumen.photos.ingest.pipeline.run_ingest", lambda *a: go.wait(10))
    job = client.post(f"/api/folders/{ready_trip.name}/analyze").json()
    try:
        r = client.post(f"/api/folders/{ready_trip.name}/analyze")
        assert r.status_code == 409 and "Espera a que termine el análisis" in r.json()["detail"]
        assert client.get("/api/folders").json()[0]["job"]["id"] == job["id"]
    finally:
        go.set()
    assert wait(job)["status"] == "done"


def test_pin_and_exclude(ready_trip):
    url = f"/api/folders/{ready_trip.name}/overrides"
    out = client.post(url, json={"id": "IMG_0002", "state": "excluded"}).json()
    it = next(i for i in out["selection"]["items"] if i["id"] == "IMG_0002")
    assert it["override"] == "excluded" and "IMG_0002" not in out["selection"]["selected"]
    assert out["timeline"] is None
    out = client.post(url, json={"id": "IMG_0002", "state": None}).json()
    assert next(i for i in out["selection"]["items"] if i["id"] == "IMG_0002")["override"] is None


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"music": None}, "Elige o sube una canción"),
        ({"music": "upload:../Roma/assets"}, "Esa canción no es válida"),
        ({"duration": "45"}, "No existe la duración «45»"),
        ({"template": "boda"}, "No existe la plantilla «boda»"),
        ({"format": "cuadrado"}, "No existe el formato «cuadrado»"),
    ],
)
def test_settings_are_checked_against_the_config(ready_trip, change, message):
    for what in ("timeline", "render"):
        body = {**settings(ready_trip), "music": "local:x.mp3", **change}
        r = client.post(f"/api/folders/{ready_trip.name}/{what}", json=body)
        assert r.status_code == 400 and message in r.json()["detail"]


def test_settings_need_an_analyzed_folder(ready_trip):
    (ready_trip.cache / "embeddings.npz").unlink()
    r = client.post(f"/api/folders/{ready_trip.name}/timeline", json=settings(ready_trip))
    assert r.status_code == 404 and "analizada" in r.json()["detail"]


@pytest.mark.ffmpeg
def test_timeline(ready_trip):
    assert client.get(f"/api/folders/{ready_trip.name}/timeline").status_code == 404
    r = client.post(f"/api/folders/{ready_trip.name}/timeline", json=settings(ready_trip, title="  ", subtitle="Otoño"))
    assert r.status_code == 200, r.text
    assert r.json()["timeline"]["shots"] == len(r.json()["selection"]["selected"])
    got = client.get(f"/api/folders/{ready_trip.name}/timeline").json()
    title = got["timeline"]["texts"][0]
    assert title["text"] == "Toledo", "en blanco: el título automático"
    assert title["subtitle"] == "Otoño"
    assert set(got["thumbs"]) == {s["photo_id"] for s in got["timeline"]["shots"]}
    assert got["song"]["wave"]


@pytest.mark.ffmpeg
def test_render_uses_its_own_timeline(ready_trip, monkeypatch):
    """Cambiar los ajustes mientras se hace el vídeo no cambia el vídeo."""
    made = {}

    def fake_render(folder, rep, workers=None, timeline=None):
        client.post(f"/api/folders/{ready_trip.name}/timeline", json=settings(ready_trip, format="horizontal"))
        made.update(timeline)
        return paths.OUTPUT / "x.mp4"

    monkeypatch.setattr("resumen.video.render.pipeline.run_render", fake_render)
    probe = {"format": {"duration": "30", "size": "5"}}
    monkeypatch.setattr("resumen.video.render.ffmpeg.probe_output", lambda out: probe)
    done = wait(client.post(f"/api/folders/{ready_trip.name}/render", json=settings(ready_trip)).json())
    assert done["status"] == "done", done["error"]
    assert made["format"]["name"] == "vertical" and done["result"]["size"] == 5
    assert client.get(f"/api/folders/{ready_trip.name}/timeline").json()["timeline"]["format"]["name"] == "horizontal"


def test_job_errors_reach_the_web_as_they_are(ready_trip, monkeypatch):
    from resumen.core.errors import UserError

    def fail(*a):
        raise UserError("Falta «exiftool».")

    monkeypatch.setattr("resumen.photos.ingest.pipeline.run_ingest", fail)
    done = wait(client.post(f"/api/folders/{ready_trip.name}/analyze").json())
    assert done["status"] == "error" and done["error"] == "Falta «exiftool»."


def test_videos_belong_to_their_folder(ready_trip):
    paths.OUTPUT.mkdir()
    mine, other = f"{ready_trip.name}_vacaciones_vertical.mp4", f"{ready_trip.name}_2_vacaciones_vertical.mp4"
    for name in (mine, other, f"{ready_trip.name}_vacaciones_vertical.tmp.mp4"):
        (paths.OUTPUT / name).write_bytes(b"x")
    assert client.get("/api/folders").json()[0]["videos"] == [mine]
    base = f"/api/folders/{ready_trip.name}/videos"
    assert client.get(f"{base}/{mine}").content == b"x"
    assert "attachment" in client.get(f"{base}/{mine}?download=true").headers["content-disposition"]
    assert client.get(f"{base}/{other}").status_code == 400
    assert client.get(f"{base}/..%2F..%2Fconfig.yaml").status_code in (400, 404)
    assert client.get(f"{base}/{ready_trip.name}_vacaciones_horizontal.mp4").status_code == 404


def test_photos_gone_after_half_an_analysis_ask_for_another(ready_trip):
    url = f"/api/folders/{ready_trip.name}/selection"
    assert client.get(url).status_code == 200
    assets = read_json(ready_trip.cache / "assets.json")
    write_json(ready_trip.cache / "assets.json", {**assets, "assets": assets["assets"][1:]})
    r = client.get(url)
    assert r.status_code == 404 and "vuelve a analizarla" in r.json()["detail"]
