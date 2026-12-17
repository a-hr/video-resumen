"""Integración de la maqueta con un viaje sintético (sin fotos reales: el recorte solo
necesita tamaños, caras y saliencia; los textos, las fuentes del proyecto)."""

import json
from datetime import datetime, timedelta

import pytest

from resumen.album.geometry.spec import spec_from_config
from resumen.album.layout.alternatives import spread_alternatives
from resumen.album.layout.inputs import LayoutError
from resumen.album.layout.locks import fit_locks
from resumen.album.layout.pipeline import run_layout
from resumen.album.models import Album
from resumen.core.config import load_config
from resumen.core.progress import Reporter

T0 = datetime(2025, 5, 7, 10, 0)


def _photo(i: int, when: datetime, lat: float, lon: float, portrait: bool) -> dict:
    w, h = (3024, 4032) if portrait else (4032, 3024)
    return {
        "id": f"IMG_{i:04d}",
        "image": f"samples/X/IMG_{i:04d}.HEIC",
        "work": f".cache/derived/{i}_w.jpg",
        "thumb": f".cache/derived/{i}_t.jpg",
        "width": w,
        "height": h,
        "taken_at": when.isoformat(),
        "ts": when.timestamp(),
        "gps": {"lat": lat, "lon": lon},
    }


def _trip(book_dir):
    """Dos destinos: 3 escenas en el primero, 2 en el segundo; 1 de cada 3 fotos, apaisada."""
    assets, items, chapters = [], [], []
    k = 0
    plan = [
        ("Venecia", 45.44, 12.33, [("Cannaregio", 7, 3), ("Dorsoduro", 6, 2), ("Giudecca", 5, 2)]),
        ("Florencia", 43.77, 11.25, [("Ponte Vecchio", 8, 3), ("Oltrarno", 6, 2)]),
    ]
    day = 0
    for ci, (name, lat, lon, scenes) in enumerate(plan):
        sc_docs = []
        for si, (sname, n_sel, n_res) in enumerate(scenes):
            ids = []
            for j in range(n_sel + n_res):
                when = T0 + timedelta(days=day, hours=si * 3, minutes=j * 7)
                a = _photo(k, when, lat + 0.002 * si, lon + 0.002 * j / 10, portrait=k % 3 != 0)
                assets.append(a)
                ids.append(a["id"])
                items.append(
                    {
                        "id": a["id"],
                        "status": "selected",
                        "chapter": ci,
                        "scene": f"{ci + 1}.{si + 1}",
                        "override": None,
                        "reasons": [],
                        "score": {"total": 0.4 + 0.5 * ((k * 37) % 11) / 10},
                        "geo": {"area": sname, "landmark": None},
                    }
                )
                k += 1
            sel, res = ids[:n_sel], ids[n_sel:]
            sc_docs.append(
                {
                    "id": f"{ci + 1}.{si + 1}",
                    "kind": "base",
                    "name": sname,
                    "generic": False,
                    "center": {"lat": lat + 0.002 * si, "lon": lon},
                    "n_candidates": n_sel + n_res,
                    "members": [*sel, *res],
                    "selected": sel,
                    "ranked": list(reversed(sel)),
                    "reserves": res,
                    "label": "x",
                    "start": T0.isoformat(),
                    "end": T0.isoformat(),
                }
            )
        day += 2
        chapters.append(
            {
                "id": f"ch{ci}",
                "name": name,
                "region": "Región",
                "dates": "7–8 de mayo",
                "start": (T0 + timedelta(days=day - 2)).isoformat(),
                "end": (T0 + timedelta(days=day - 1)).isoformat(),
                "center": {"lat": lat, "lon": lon},
                "n_candidates": 30,
                "spreads": 3,
                "hero": None,
                "show_scenes": True,
                "scenes": sc_docs,
            }
        )
    cover, closer = chapters[0]["scenes"][0]["selected"][0], chapters[-1]["scenes"][-1]["selected"][-1]
    story = {
        "folder": "samples/X",
        "name": "X",
        "cover": cover,
        "closer": closer,
        "chapters": chapters,
        "items": items,
        "stats": {"photos": len(assets)},
        "budget": {"pages": 2 + 2 * (1 + sum(c["spreads"] for c in chapters))},
        "trip": {
            "title": "Norte de Italia",
            "dates": "7–10 de mayo de 2025",
            "days": 4,
            "km": 230.0,
            "route": ["Venecia", "Florencia"],
            "countries": ["IT"],
            "start": T0.isoformat(),
            "end": (T0 + timedelta(days=3)).isoformat(),
        },
    }
    analysis = {
        "features": {a["id"]: {"faces": [[0.42, 0.3, 0.12, 0.09, 0.9]] if i % 2 else []} for i, a in enumerate(assets)}
    }
    feats = {"features": {a["id"]: {"palette": {"lab": [60, 0, 5]}} for a in assets}}
    for name, doc in (
        ("story", story),
        ("assets", {"assets": assets}),
        ("analysis", analysis),
        ("album_features", feats),
    ):
        (book_dir / f"{name}.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return story


@pytest.fixture
def built(book_dir):
    story = _trip(book_dir)
    return story, run_layout("samples/X", Reporter())


def test_book_has_the_budgeted_pages_and_validates(built):
    story, doc = built
    Album.model_validate(doc)
    assert doc["pages"] == story["budget"]["pages"]
    spec = spec_from_config(load_config()["album"], doc["pages"])
    assert [tuple(s["pages"]) for s in doc["spreads"]] == spec.spreads()
    kinds = [s["kind"] for s in doc["spreads"]]
    assert kinds[0] == "title" and kinds[1] == "front" and kinds[-1] == "closing"
    assert kinds.count("opening") == 2


def test_every_selected_photo_appears_once(built):
    story, doc = built
    placed = [e["photo_id"] for s in doc["spreads"] for e in s["elements"] if e["type"] == "photo"]
    assert len(placed) == len(set(placed))
    selected = {i for ch in story["chapters"] for sc in ch["scenes"] for i in sc["selected"]}
    assert selected - set(placed) == set(doc["stats"]["skipped_ids"])
    assert story["cover"] in placed and story["closer"] in placed


def test_elements_stay_inside_their_pages(built):
    _, doc = built
    spec = spec_from_config(load_config()["album"], doc["pages"])
    b = spec.bleed
    for s in doc["spreads"]:
        for e in s["elements"]:
            x, y, w, h = e["rect"]
            assert -b - 1e-6 <= x and x + w <= 2 * spec.width + b + 1e-6, (s["index"], e["id"])
            assert -b - 1e-6 <= y and y + h <= spec.height + b + 1e-6, (s["index"], e["id"])
            if e["type"] != "photo":  # textos y mapas, dentro de la zona segura de su página
                side = spec.side(e["pages"][0])
                sx, sy, sw, sh = spec.to_spread(spec.safe_box(side), side)
                assert sx - 0.05 <= x and x + w <= sx + sw + 0.05 and sy - 0.05 <= y and y + h <= sy + sh + 0.05, e[
                    "id"
                ]


def test_layout_is_deterministic(book_dir):
    _trip(book_dir)
    a = run_layout("samples/X", Reporter())
    b = run_layout("samples/X", Reporter())
    for d in (a, b):
        d.pop("created"), d.pop("timings")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_without_closer_the_last_page_is_only_the_colophon(book_dir):
    story = _trip(book_dir)
    story["closer"] = None
    (book_dir / "story.json").write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
    last = run_layout("samples/X", Reporter())["spreads"][-1]
    assert last["templates"][0] == "closing-text"
    assert last["elements"] and all(e["type"] == "text" for e in last["elements"])


def test_overflowing_pinned_photos_never_break_the_book(book_dir):
    """Más fijadas de las que caben: el libro sale igual y avisa, con nombres, de las que no entran."""
    story = _trip(book_dir)
    for ch in story["chapters"]:
        ch["spreads"] = 2
    story["budget"]["pages"] = 2 + 2 * (1 + 4)
    for it in story["items"]:
        it["override"] = "pinned"
    (book_dir / "story.json").write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
    doc = run_layout("samples/X", Reporter())
    placed = {e["photo_id"] for s in doc["spreads"] for e in s["elements"] if e["type"] == "photo"}
    pinned = {i for ch in story["chapters"] for sc in ch["scenes"] for i in sc["selected"]}
    lost = pinned - placed
    assert lost and any("fijada" in w for w in doc["warnings"])
    assert lost <= set(doc["stats"]["skipped_ids"])


def test_missing_inputs_say_what_to_run(book_dir):
    with pytest.raises(LayoutError, match="resumen album story"):
        run_layout("samples/X", Reporter())


# --- ediciones del usuario -----------------------------------------------------------------


def _layout(book_dir, edits=None, story=None):
    if story is not None:
        (book_dir / "story.json").write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
    if edits is not None:
        (book_dir / "album_overrides.json").write_text(json.dumps(edits), encoding="utf-8")
    return run_layout("samples/X", Reporter())


def _bodies(doc):
    return [
        [e["photo_id"] for e in s["elements"] if e["type"] == "photo"] for s in doc["spreads"] if s["kind"] == "body"
    ]


def _held(doc):
    from resumen.album.edits.snapshot import held_of

    return [held_of(s).model_dump() for s in doc["spreads"] if s["kind"] == "body"]


def test_held_spreads_give_back_the_same_book(book_dir):
    story = _trip(book_dir)
    for sc in (sc for ch in story["chapters"] for sc in ch["scenes"]):
        sc["reserves"] = []  # como en modo manual
    doc = _layout(book_dir, story=story)
    again = _layout(book_dir, {"spreads": _held(doc)})
    assert [s["elements"] for s in again["spreads"]] == [s["elements"] for s in doc["spreads"]]
    assert not any(s["locked"] for s in again["spreads"])


def test_pinned_spread_is_marked_and_survives(book_dir):
    _trip(book_dir)
    doc = _layout(book_dir)
    held = {**_held(doc)[1], "pinned": True}
    again = _layout(book_dir, {"spreads": [held]})
    assert _bodies(doc)[1] in _bodies(again) and sum(s["locked"] for s in again["spreads"]) == 1
    held["pages"][0][0] = "IMG_9999"  # una foto que ya no está: se suelta y se avisa
    again = _layout(book_dir, {"spreads": [held]})
    assert not any(s["locked"] for s in again["spreads"]) and any("quedado libre" in w for w in again["warnings"])


def test_manual_crop_changes_only_that_photo(book_dir):
    _trip(book_dir)
    doc = _layout(book_dir)
    pid = _bodies(doc)[0][0]
    again = _layout(book_dir, {"crops": {pid: {"x": 0.1, "y": 0.1, "zoom": 2}}})
    for a, b in zip(
        (e for s in doc["spreads"] for e in s["elements"]), (e for s in again["spreads"] for e in s["elements"])
    ):
        if a.get("photo_id") == pid:
            assert b["crop_manual"] and b["rect"] == a["rect"] and b["dpi"] < a["dpi"]
            ratio = (b["crop"][2] / b["crop"][3]) / (a["crop"][2] / a["crop"][3])
            assert ratio == pytest.approx(1, abs=1e-3)
        else:
            assert a == b


def test_own_captions_and_editable_texts(book_dir):
    _trip(book_dir)
    doc = _layout(book_dir)
    caps = [t for s in doc["spreads"] for t in s["texts"] if t["kind"] == "caption"]
    assert caps and all(t["value"] == t["auto"] for t in caps)
    assert {"title", "dates", "chapter", "scene", "caption"} == {t["kind"] for s in doc["spreads"] for t in s["texts"]}
    again = _layout(book_dir, {"texts": {caps[0]["key"]: "Con los abuelos", caps[1]["key"]: ""}})
    texts = {e["id"]: e["text"] for s in again["spreads"] for e in s["elements"] if e["type"] == "text"}
    assert "Con los abuelos" in texts.values()
    now = {t["key"]: t for s in again["spreads"] for t in s["texts"]}
    assert now[caps[0]["key"]]["auto"] == caps[0]["auto"] and now[caps[1]["key"]]["value"] == ""
    n = lambda d: sum(e["type"] == "text" and e["style"] == "caption" for s in d["spreads"] for e in s["elements"])  # noqa: E731
    assert n(again) == n(doc) - 1


def test_own_template_for_a_single_photo_page(book_dir):
    story = _trip(book_dir)
    doc = _layout(book_dir, {"templates": {story["cover"]: "front-photo-mat"}})
    assert doc["spreads"][1]["templates"][1] == "front-photo-mat"
    doc = _layout(book_dir, {"templates": {story["cover"]: "p1-portrait"}})  # no vale ahí: se ignora
    assert doc["spreads"][1]["templates"][1].startswith("front-photo")


def test_alternatives_read_the_book(book_dir):
    _trip(book_dir)
    doc = _layout(book_dir)
    ids = max(_bodies(doc), key=len)
    alts = spread_alternatives("samples/X", ids, limit=4)
    assert 2 <= len(alts) <= 4
    for a in alts:
        assert sorted(i for p in a["pages"] for i in p) == sorted(ids) == sorted(e["photo_id"] for e in a["photos"])
        assert len(a["pages"]) == len(a["templates"])
    assert spread_alternatives("samples/X", ids[:1]) == [] and spread_alternatives("samples/X", []) == []


def test_a_stray_photo_releases_only_its_smallest_neighbour():
    from resumen.album.edits.document import HeldSpread
    from resumen.album.pagination.model import PhotoIn

    photos = [
        PhotoIn(
            id=i, scene="1", ts=float(k), value=0.5, must=True, pinned=True, aspect=0.75, lab=None, label_scene=False
        )
        for k, i in enumerate("abcdefgh")
    ]
    ts = {p.id: p.ts for p in photos}
    held = lambda ids, pinned=False: HeldSpread(templates=["l", "r"], pages=[list(ids), []], pinned=pinned)  # noqa: E731
    keep, low, high = fit_locks(photos, [held("abc"), held("ef"), held("gh")], ts, 2.0, None, 6)
    assert [h.ids for h in keep] == [list("abc"), list("gh")] and (low, high) == (3, 3)
    keep, *_ = fit_locks(photos, [held("abc"), held("ef", True), held("gh")], ts, 2.0, None, 6)
    assert [h.ids for h in keep] == [list("ef"), list("gh")], "antes uno normal que uno fijado a propósito"
    keep, low, _ = fit_locks(photos, [held("ab"), held("cdef"), held("gh")], ts, 2.0, 1, 6)
    assert not keep and low == 1
