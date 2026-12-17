"""Capítulos de story.json: sus escenas con las fotos elegidas y las reservas."""

from __future__ import annotations

from datetime import datetime

from resumen.core.dates import format_dates
from resumen.core.geo import haversine_km
from resumen.core.text import fold_name

from .candidates import Candidates
from .curate import Curator, ScenePick, chapter_photo_target
from .manual import manual_spreads, text_for
from .naming import mode_name, slug, time_label
from .roles import BookPlan, Similarity, weak_score
from .structure import base_items, items_of
from .trip import Trip


def build_chapter_docs(cand: Candidates, trip: Trip, plan: BookPlan, similar: Similarity) -> list[dict]:
    selection, album = cand.cfg["selection"], cand.cfg["album"]
    curator = Curator(
        score={it["id"]: it["total"] for it in cand.pool},
        shots={it["id"]: it["shot"] for it in cand.pool},
        sim=similar.cosine,
        div=similar.rescaled,
        weak=weak_score(cand, trip),
        redundant=selection["redundant_cos"],
        near_dup=selection["near_dup_cos"],
        cfg=album["curation"],
        pages_cfg=cand.pages_cfg,
        already=sorted(plan.roles),
    )
    docs: list[dict] = []
    for k in range(len(trip.chapters)):
        docs.append(_chapter(cand, trip, plan, curator, k, {d["auto_name"] for d in docs}))
    return docs


def _chapter(cand: Candidates, trip: Trip, plan: BookPlan, curator: Curator, k: int, visited: set[str]) -> dict:
    raw, hero, n_spreads = trip.chapters[k], plan.heroes[k], plan.spreads[k]
    idx, base = items_of(raw), base_items(raw)
    photos = [trip.photos[i] for i in idx]
    name = trip.chapter_name(base)
    scenes = trip.scenes(raw, name, max(1, n_spreads - 1))

    taken = plan.roles | {hero}
    bodies = [[i for i in (trip.photos[j]["id"] for j in s["items"]) if i not in taken] for s in scenes]
    available = len(photos) - sum(it["id"] in plan.roles for it in photos)
    target = chapter_photo_target(n_spreads, available, cand.pages_cfg["photos_per_page"])
    if cand.manual is None:
        pinned = {it["id"] for it in photos if it["pinned"]}
        picks = curator.chapter(bodies, pinned, target, hero)
    else:
        picks = curator.by_hand(bodies, set(cand.manual))
    scene_docs = [
        _scene(cand, trip, s, f"{k + 1}.{n}", name, taken, pick) for n, (s, pick) in enumerate(zip(scenes, picks), 1)
    ]

    dates = [datetime.fromisoformat(it["taken_at"]) for it in photos]
    places = [trip.photos[i]["place"] for i in base if trip.photos[i].get("place")]
    region = mode_name([p["region"] for p in places])
    least = trip.cfg["subsections_min_photos"]
    return {
        "id": f"{slug(name)}-{dates[0]:%Y%m%d}",
        "name": text_for(cand.edits.texts, "chapter", [it["id"] for it in photos]) or name,
        "auto_name": name,
        "revisit": name in visited,
        "region": trip.aliases.get(region, region) if region else None,
        "country": mode_name([p["country"] for p in places]),
        "dates": format_dates(dates),
        "start": photos[0]["taken_at"],
        "end": photos[-1]["taken_at"],
        "center": trip.center(base),
        "n_candidates": len(photos),
        "spreads": n_spreads,
        "target": target,
        "hero": hero,
        "show_scenes": len(photos) >= least and len(scene_docs) >= 2,
        "scenes": scene_docs,
    }


def _scene(
    cand: Candidates, trip: Trip, scene: dict, scene_id: str, chapter: str, taken: set[str | None], pick: ScenePick
) -> dict:
    photos = [trip.photos[i] for i in scene["items"]]
    auto = _scene_name(trip, scene, chapter)
    own = text_for(cand.edits.texts, "scene", [it["id"] for it in photos])
    places = []
    if scene["kind"] != "base":
        cities = (trip.spanish(it["place"]["city"], it["gps"]) for it in photos if it.get("place"))
        places = list(dict.fromkeys(cities))
    when = {it["id"]: it["ts"] for it in photos}
    return {
        "id": scene_id,
        "kind": scene["kind"],
        "name": own or auto or chapter,
        "generic": not own if own is not None else auto is None,  # sin nombre: la maqueta no pone rótulo
        "auto_name": auto,
        "landmark": mode_name([it["geo"].get("landmark") for it in photos], trip.geo_cfg["landmark_often_share"]),
        "places": places,
        "label": time_label(photos),
        "start": photos[0]["taken_at"],
        "end": photos[-1]["taken_at"],
        "center": trip.center(scene["items"]),
        "n_candidates": len(photos),
        "members": [it["id"] for it in photos],
        "quota": len(pick.chosen),
        "selected": sorted(pick.chosen, key=lambda i: (when[i], i)),
        "ranked": pick.chosen,
        "reserves": pick.reserves,
        "roles": [it["id"] for it in photos if it["id"] in taken],
    }


def _scene_name(trip: Trip, scene: dict, chapter: str) -> str | None:
    if scene["kind"] == "transit":
        return "En ruta"
    if scene["kind"] == "excursion":
        city = trip.city_of(scene["items"])
        if city and fold_name(city) != fold_name(chapter):
            return city
    return scene["name"]


def place_undated(cand: Candidates, plan: BookPlan, chapters: list[dict]) -> None:
    """Las fijadas sin fecha van a la escena más cercana por GPS, o a la última."""
    undated = [it for it in cand.pool if it["undated"]]
    scenes = [sc for ch in chapters for sc in ch["scenes"]]
    if not undated or not scenes:
        return
    located = [sc for sc in scenes if sc["center"]]
    for it in undated:
        sc = scenes[-1]
        if it.get("gps") and located:
            sc = min(located, key=lambda x: haversine_km(x["center"], it["gps"]))
        sc["selected"].append(it["id"])
        sc["ranked"].append(it["id"])
    if cand.manual is None:
        return
    for ch in chapters:  # sin fecha también ocupan sitio
        n = sum(len(sc["selected"]) for sc in ch["scenes"])
        n = n if n or ch["hero"] else -1
        ch["spreads"] = manual_spreads([ch["spreads"]], [n], [(0, 0)], plan.density)[0]
