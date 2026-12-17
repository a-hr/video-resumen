"""Rutas del álbum: estado, ediciones, otras maquetas, Live Photos y PDF."""

import json
import threading

import pytest
from support.client import client, wait

from resumen.album import live, service
from resumen.album.edits import load_edits
from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json, write_json


@pytest.fixture
def folder(ready_trip) -> str:
    return ready_trip.name


def books(state):
    return [
        (tuple(s["templates"]), tuple(e["photo_id"] for e in s["elements"] if e["type"] == "photo"))
        for s in state["album"]["spreads"]
    ]


def edit(name, *ops, status=200):
    r = client.post(f"/api/album/{name}/edit", json={"ops": list(ops)})
    assert r.status_code == status, r.text[:300]
    return r.json()


def test_state_has_what_the_page_needs(folder):
    st = client.get(f"/api/album/{folder}").json()
    assert not st["manual"] and not st["edited"]
    ids = {i["id"] for i in st["items"]}
    assert {e for _, sp in books(st) for e in sp} <= ids
    assert all(i["thumb"].startswith("/api/derived/") for i in st["items"])
    text = str(st["album"])
    assert ".JPG" not in text, "la página no necesita rutas de los originales"
    assert "cover" not in st["album"]
    assert client.get(st["album"]["style"]["fonts"][0]["url"]).status_code == 200


def test_remove_undo_and_reset(folder):
    st = client.get(f"/api/album/{folder}").json()
    body = next(
        s
        for s in st["album"]["spreads"]
        if s["kind"] == "body" and len([e for e in s["elements"] if e["type"] == "photo"]) >= 2
    )
    pid = next(e["photo_id"] for e in body["elements"] if e["type"] == "photo")
    new = edit(folder, {"op": "remove", "id": pid})
    assert new["manual"] and pid not in {i for _, sp in books(new) for i in sp}
    assert len(set(books(new)) - set(books(st))) <= 1, "solo cambia su pliego"
    back = client.put(f"/api/album/{folder}/edits", json=st["edits"]).json()
    assert books(back) == books(st) and not back["edited"]


def test_alternative_is_applied_as_seen(folder):
    st = client.get(f"/api/album/{folder}").json()
    sp = next(s for s in st["album"]["spreads"] if s["kind"] == "body")
    ids = [e["photo_id"] for e in sp["elements"] if e["type"] == "photo"]
    alts = client.post(f"/api/album/{folder}/alternatives", json={"ids": ids}).json()["alternatives"]
    if len(alts) < 2:
        pytest.skip("un pliego con una sola maqueta posible")
    new = edit(
        folder, {"op": "arrange", "spread": sp["index"], "layout": {k: alts[1][k] for k in ("templates", "pages")}}
    )
    got = new["album"]["spreads"][sp["index"]]
    assert got["templates"] == alts[1]["templates"]
    assert [e["rect"] for e in got["elements"] if e["type"] == "photo"] == [e["rect"] for e in alts[1]["photos"]]


def test_errors_leave_everything_as_it_was(folder):
    before = client.get(f"/api/album/{folder}").json()
    everyone = [i["id"] for i in before["items"]]
    r = edit(folder, {"op": "include", "ids": everyone, "value": False}, status=400)
    assert "ninguna foto" in r["detail"]
    assert "No existe" in edit(folder, {"op": "remove", "id": "nope"}, status=400)["detail"]
    edit(folder, {"op": "lock", "spread": 3, "value": True}, {"op": "relayout"}, status=400)
    edit(folder, {"op": "text", "key": "raro", "value": "x"}, status=422)
    assert client.get(f"/api/album/{folder}").json()["edits"] == before["edits"]


def test_names_are_validated():
    # «..%2F..» se normaliza a «/»: si la web está compilada responde su página, nunca un álbum
    assert "schema" not in client.get("/api/album/..%2F..").text[:200]
    assert client.get("/api/album/..%2Fsamples").status_code in (400, 404)
    assert client.get("/api/album/.oculta").status_code in (400, 404)
    assert client.get("/api/album/no-existe").status_code == 404
    assert client.get("/api/album/fonts/..%2F..%2Fconfig.yaml").status_code in (400, 404)
    assert client.post("/api/album/no-existe/build").status_code == 404


def test_export_makes_the_pdf_and_knows_when_it_is_old(folder):
    assert client.get(f"/api/album/{folder}").json()["pdf"] is None
    job = client.post(f"/api/album/{folder}/export", json={"wrap": True, "spine_mm": 12}).json()
    assert job["kind"] == "pdf"
    done = wait(job)
    assert done["status"] == "done", done["error"]
    pdf = client.get(f"/api/album/{folder}").json()["pdf"]
    assert pdf["fresh"] and pdf["spine_mm"] == 12
    assert not [c for c in pdf["checks"] if c["level"] == "error"]
    r = client.get(pdf["files"][0]["url"])
    assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    assert client.get(f"/api/album/{folder}/files/album.json").status_code == 404
    new = edit(folder, {"op": "text", "key": "title", "value": "Otro título"})
    assert not new["pdf"]["fresh"]
    assert client.post(f"/api/album/{folder}/export", json={"wrap": True, "spine_mm": 500}).status_code == 422


def test_style_changes_the_look_not_the_photos(folder):
    before = client.get(f"/api/album/{folder}").json()
    assert before["style"] == "clasico" and {s["id"] for s in before["styles"]} >= {"clasico", "minimal"}
    after = edit(folder, {"op": "style", "value": "minimal"})
    ids = lambda st: sorted(i["id"] for i in st["items"] if i["role"])  # noqa: E731
    assert after["style"] == after["album"]["style"]["name"] == "minimal" and ids(after) == ids(before)
    assert not any(e["bleed"] for s in after["album"]["spreads"] for e in s["elements"] if e["type"] == "photo")
    assert edit(folder, {"op": "style", "value": "nada"}, status=400)["detail"].startswith("No existe el estilo «nada»")


@pytest.mark.ffmpeg
def test_live_photo_as_sequence_or_another_moment(ready_trip, monkeypatch):
    monkeypatch.setattr(live, "_detector", object())  # el de verdad se descarga
    monkeypatch.setattr(live, "detect_faces", lambda image, detector: [])
    monkeypatch.setattr(paths, "DERIVED", ready_trip.cache / "derived")
    st = client.get(f"/api/album/{ready_trip.name}").json()
    still = next(i["id"] for i in st["items"] if i["kind"] != "live")
    assert client.get(f"/api/album/{ready_trip.name}/live/{still}").status_code == 404
    strip = client.get(f"/api/album/{ready_trip.name}/live/{ready_trip.live}").json()
    assert len(strip["sequence"]) == 4 and set(strip["sequence"]) <= {f["t"] for f in strip["frames"]}
    assert client.get(strip["frames"][0]["url"]).status_code == 200

    def photos(state):
        return {e["photo_id"]: e for s in state["album"]["spreads"] for e in s["elements"] if e["type"] == "photo"}

    def rects(state):
        return {i: e["rect"] for i, e in photos(state).items()}

    def frames(times):
        new = edit(ready_trip.name, {"op": "frames", "id": ready_trip.live, "times": times})
        return new, photos(new)[ready_trip.live]

    seq, el = frames(strip["sequence"])
    assert rects(seq) == rects(st) and not seq["manual"]  # nada más se mueve
    assert [f["t"] for f in el["frames"]] == strip["sequence"] and "original" not in el["frames"][0]["image"]
    _, el = frames(strip["sequence"][:1])
    assert el["live_t"] == strip["sequence"][0] and not el["frames"]
    assert el["dpi"] < photos(st)[ready_trip.live]["dpi"]
    assert frames(None)[1]["live_t"] is None


def test_build_from_photos_to_book(ready_trip):
    (ready_trip.cache / "analysis.json").unlink()
    (ready_trip.cache / "album.json").unlink()
    assert client.get(f"/api/album/{ready_trip.name}").status_code == 404
    done = wait(client.post(f"/api/album/{ready_trip.name}/build").json())
    assert done["status"] == "done", done["error"]
    assert {e["stage"].split(" ")[0] for e in done["log"]} >= {"EXIF", "Capítulos"}
    assert client.get(f"/api/album/{ready_trip.name}").json()["items"]


def test_a_book_from_an_older_version_is_rebuilt_with_its_edits(ready_trip):
    edit(ready_trip.name, {"op": "text", "key": "title", "value": "Mi título"})
    album = json.loads((ready_trip.cache / "album.json").read_text(encoding="utf-8"))
    del album["style"]["name"]
    (ready_trip.cache / "album.json").write_text(json.dumps(album), encoding="utf-8")
    st = client.get(f"/api/album/{ready_trip.name}").json()
    assert st["album"]["title"] == "Mi título" and st["album"]["style"]["name"] == st["style"]


def forget(ready_trip) -> str:
    """Una foto del libro ya no está en la carpeta y el análisis se ha rehecho sin ella."""
    st = client.get(f"/api/album/{ready_trip.name}").json()
    gone = next(i for s, ids in books(st) for i in ids[1:])
    assets = read_json(ready_trip.cache / "assets.json")
    assets["assets"] = [a for a in assets["assets"] if a["id"] != gone]
    write_json(ready_trip.cache / "assets.json", assets)
    return gone


def test_a_book_whose_photos_are_gone_is_rebuilt_with_its_edits(ready_trip):
    edit(ready_trip.name, {"op": "text", "key": "title", "value": "Mi título"})
    gone = forget(ready_trip)
    r = client.get(f"/api/album/{ready_trip.name}")
    assert r.status_code == 200, r.text[:300]
    assert gone not in {i["id"] for i in r.json()["items"]} | {i for _, ids in books(r.json()) for i in ids}
    assert r.json()["album"]["title"] == "Mi título"


def test_a_bug_is_not_blamed_on_the_edit(ready_trip, monkeypatch):
    """Solo se explica como «no se puede» lo que el usuario puede arreglar; y todo queda como estaba."""
    rebuild, broken = service.rebuild, iter([ValueError("operands could not be broadcast together")])

    def once(*args, **kwargs):
        for e in broken:
            raise e
        return rebuild(*args, **kwargs)

    before = load_edits(ready_trip.folder)
    monkeypatch.setattr(service, "rebuild", once)
    with pytest.raises(ValueError, match="broadcast") as e:
        service.replace_edits(ready_trip.folder, before.model_copy(update={"pages": 30}))
    assert not isinstance(e.value, UserError)
    assert load_edits(ready_trip.folder) == before


def test_no_edits_while_the_book_is_being_rebuilt(ready_trip, monkeypatch):
    go = threading.Event()
    monkeypatch.setattr("resumen.album.service.rebuild", lambda *a, **k: go.wait(10))
    job = client.post(f"/api/album/{ready_trip.name}/build").json()
    try:
        r = client.post(f"/api/album/{ready_trip.name}/edit", json={"ops": [{"op": "relayout"}]})
        assert r.status_code == 409
        again = client.post(f"/api/album/{ready_trip.name}/build")
        assert again.status_code == 409 and "el álbum" in again.json()["detail"]
    finally:
        go.set()
    assert wait(job)["status"] == "done"


@pytest.mark.local
def test_edit_and_undo_on_a_real_trip(local_trip):
    st = client.get(f"/api/album/{local_trip}").json()
    body = next(s for s in st["album"]["spreads"] if s["kind"] == "body")
    pid = next(e["photo_id"] for e in body["elements"] if e["type"] == "photo")
    new = edit(local_trip, {"op": "remove", "id": pid})
    assert pid not in {i for _, sp in books(new) for i in sp}
    assert books(client.put(f"/api/album/{local_trip}/edits", json=st["edits"]).json()) == books(st)
