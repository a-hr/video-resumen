"""Pasar de automático a manual y leer el libro tal como está."""

from __future__ import annotations

import bisect

from .document import Edits, HeldSpread, Roles


def photo_elements(spread: dict) -> list[dict]:
    return [e for e in spread["elements"] if e["type"] == "photo"]


def placed_ids(album: dict) -> list[str]:
    return [e["photo_id"] for s in album["spreads"] for e in photo_elements(s)]


def held_of(spread: dict) -> HeldSpread:
    """Un pliego de cuerpo de album.json tal como está (las fotos vienen en el orden de sus huecos)."""
    els = photo_elements(spread)
    if len(spread["templates"]) == 1:
        pages = [[e["photo_id"] for e in els]]
    else:
        pages = [[e["photo_id"] for e in els if e["pages"][0] == p] for p in spread["pages"]]
    return HeldSpread(templates=spread["templates"], pages=pages, pinned=bool(spread.get("locked")))


def median_ts(ids: list[str], ts: dict[str, float]) -> float | None:
    known = sorted(ts[i] for i in ids if i in ts)
    return known[(len(known) - 1) // 2] if known else None


def timestamps(story: dict) -> dict[str, float]:
    return {it["id"]: it["ts"] for it in story["items"] if it.get("ts") is not None}


def home_scenes(story: dict) -> dict[str, tuple[int | None, str | None]]:
    """Capítulo (nº) y escena donde va cada foto, también las descartadas: la escena de la foto
    más cercana en el tiempo. Las que no son del viaje o no tienen fecha, sin sitio."""
    out: dict[str, tuple[int | None, str | None]] = {}
    ts = timestamps(story)
    timeline = []
    for ci, ch in enumerate(story["chapters"]):
        for sc in ch["scenes"]:
            for i in [*sc["members"], *sc["selected"]]:
                out[i] = (ci, sc["id"])
            timeline += [(ts[i], ci, sc["id"]) for i in sc["members"] if i in ts]
    timeline.sort()
    keys = [t[0] for t in timeline]
    for it in story["items"]:
        i = it["id"]
        if i in out:
            continue
        lost = it["status"] == "outlier" or any(r["code"] == "undated" for r in it["reasons"])
        if lost or not timeline or i not in ts:
            out[i] = (None, None)
            continue
        k = bisect.bisect_left(keys, ts[i])
        near = min((j for j in (k - 1, k) if 0 <= j < len(keys)), key=lambda j: abs(keys[j] - ts[i]))
        out[i] = timeline[near][1:]
    return out


def sync_book(ed: Edits, story: dict, album: dict) -> None:
    """En modo manual, el documento guarda el libro tal como ha quedado: papeles y pliegos.

    Así añadir un paisaje mejor no cambia la portada, y la próxima edición parte de lo que se
    ve. Los momentos (`anchor`) se dejan estrictamente crecientes para que el orden del libro
    no cambie aunque un pliego lleve fotos de otro rato.
    """
    if ed.selection is None:
        return
    by_role: dict[str, list[str]] = {"cover": [], "closer": [], "hero": []}
    for s in album["spreads"]:
        for e in photo_elements(s):
            if e["role"] in by_role:
                by_role[e["role"]].append(e["photo_id"])
    ed.roles = Roles(
        cover=next(iter(by_role["cover"]), None), closer=next(iter(by_role["closer"]), None), heroes=by_role["hero"]
    )
    ts = timestamps(story)
    known = {frozenset(h.ids): h.anchor for h in ed.spreads}
    ed.spreads = []
    chapter, last = None, 0.0
    for s in album["spreads"]:
        if s["kind"] != "body":
            continue
        held = held_of(s)
        at = known.get(frozenset(held.ids))
        at = at if at is not None else (median_ts(held.ids, ts) or 0.0)
        if s["chapter"] == chapter:
            at = max(at, last + 0.001)
        chapter, last = s["chapter"], at
        held.anchor = at
        ed.spreads.append(held)
    ed.pages = None


def freeze(ed: Edits, story: dict, album: dict) -> None:
    """Pasa a modo manual con el libro tal como se ve."""
    if ed.selection is None:
        ed.selection = list(dict.fromkeys(placed_ids(album)))
        ed.photos = {}
        sync_book(ed, story, album)
