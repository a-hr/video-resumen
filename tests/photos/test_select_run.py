"""Selección completa y su contact sheet sobre el viaje sintético."""

import pytest

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json, write_json
from resumen.core.progress import Reporter
from resumen.photos.select.contact_sheet import build_contact_sheet
from resumen.photos.select.inputs import load_inputs
from resumen.photos.select.pipeline import run_select


def test_folder_without_analysis_is_explained(workspace):
    with pytest.raises(UserError, match='resumen prepare "samples/Viaje"'):
        load_inputs("samples/Viaje")


def test_new_photos_without_analysis_are_noticed(trip):
    path = paths.CACHE / "Viaje" / "assets.json"
    doc = read_json(path)
    doc["assets"].append({**doc["assets"][0], "id": "NUEVA"})
    write_json(path, doc)
    with pytest.raises(UserError, match="Hay fotos nuevas"):
        load_inputs(trip)


def test_selection_is_repeatable_and_obeys_the_user(trip):
    doc = run_select(trip, 6, Reporter())
    assert len(doc["selected"]) == 6 and doc["opener"] == doc["selected"][0] and doc["closer"] == doc["selected"][-1]
    assert run_select(trip, 6, Reporter())["selected"] == doc["selected"]

    out, left = doc["selected"][1], next(i["id"] for i in doc["items"] if i["id"] not in doc["selected"])
    write_json(paths.CACHE / "Viaje" / "overrides.json", {out: "excluded", left: "pinned"})
    chosen = run_select(trip, 6, Reporter())["selected"]
    assert left in chosen and out not in chosen and len(chosen) == 6


def test_contact_sheet_shows_every_photo_and_escapes_text(trip):
    doc = read_json(paths.CACHE / "Viaje" / "assets.json")
    doc["assets"][0]["place"]["city"] = "<b>Villa</b>"
    write_json(paths.CACHE / "Viaje" / "assets.json", doc)
    run_select(trip, 6, Reporter())
    html = build_contact_sheet(trip).read_text(encoding="utf-8")
    assert all(a["id"] in html for a in doc["assets"])
    assert "&lt;b&gt;Villa" in html and "<b>Villa" not in html
    assert '="../derived/' in html
