"""story.json: el viaje, su presupuesto y qué ha sido de cada foto."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from resumen.core.geo import haversine_km
from resumen.core.progress import Reporter
from resumen.photos.places import auto_title

from .candidates import Candidates
from .curate import spreads_in
from .roles import BookPlan
from .trip import Trip

STORY_SCHEMA = "resumen.story/1"


def story_document(cand: Candidates, trip: Trip, plan: BookPlan, chapters: list[dict], rep: Reporter) -> dict:
    cfg, scenes = cand.pages_cfg, [sc for ch in chapters for sc in ch["scenes"]]
    pages = 2 + 2 * (cfg["front_spreads"] + sum(ch["spreads"] for ch in chapters))
    n_selected = sum(len(sc["selected"]) for sc in scenes) + sum(bool(ch["hero"]) for ch in chapters) + len(plan.roles)
    return {
        "schema": STORY_SCHEMA,
        "folder": cand.assets_doc["folder"],
        "name": cand.assets_doc["name"],
        "created": datetime.now().astimezone().isoformat(),
        "trip": _trip(cand, trip, chapters),
        "budget": {
            "pages": pages,
            "spreads": spreads_in(pages),
            "front_spreads": cfg["front_spreads"],
            "photos": n_selected,
            "photos_per_page": cfg["photos_per_page"],
            "auto": cfg["auto"],
        },
        "manual": cand.manual is not None,
        "cover": plan.cover,
        "closer": plan.closer,
        "chapters": chapters,
        "outliers": trip.outliers,
        "items": _items(cand, trip, plan, chapters),
        "geo": {"entries": len(trip.gazetteer), "countries": trip.countries},
        "stats": {
            "photos": len(cand.assets),
            "candidates": len(trip.photos),
            "selected": n_selected,
            "reserves": sum(len(sc["reserves"]) for sc in scenes),
            "chapters": len(chapters),
            "scenes": len(scenes),
            "outliers": len(trip.outliers),
            "discarded_by": dict(Counter(r["code"] for rs in cand.reasons.values() for r in rs[:1])),
            "dup_groups": len(cand.dup_groups),
        },
        "timings": dict(rep.timings),
    }


def _trip(cand: Candidates, trip: Trip, chapters: list[dict]) -> dict:
    by_id, texts = {a["id"]: a for a in cand.assets}, cand.edits.texts
    title, dates = auto_title([by_id[i] for i in trip.ids], trip.folder_name, trip.aliases, trip.given_name)
    route = list(dict.fromkeys(ch["name"] for ch in chapters))
    if len(route) > 1 and not trip.given_name:  # varios destinos: mejor la carpeta que uno solo de ellos
        title = trip.folder_name.replace("_", " ").replace("-", " ").strip() or title
    stops = [sc["center"] for ch in chapters for sc in ch["scenes"] if sc["center"]]
    return {
        "title": texts.get("title") or title,
        "dates": texts.get("dates") or dates,
        "dates_custom": bool(texts.get("dates")),
        "auto_title": title,
        "days": len({datetime.fromisoformat(it["taken_at"]).date() for it in trip.photos}),
        "km": round(sum(haversine_km(a, b) or 0.0 for a, b in zip(stops, stops[1:])), 1),
        "route": route,
        "countries": trip.countries,
        "start": trip.photos[0]["taken_at"] if trip.photos else None,
        "end": trip.photos[-1]["taken_at"] if trip.photos else None,
    }


def _items(cand: Candidates, trip: Trip, plan: BookPlan, chapters: list[dict]) -> list[dict]:
    """Cada foto de la carpeta, con lo que ha sido de ella y por qué."""
    place_of: dict[str, tuple[int, str]] = {}
    status = dict.fromkeys(trip.outliers, "outlier") | dict.fromkeys(trip.ids, "candidate")
    for k, ch in enumerate(chapters):
        for sc in ch["scenes"]:
            place_of |= dict.fromkeys(sc["members"] + sc["selected"], (k, sc["id"]))
            status |= dict.fromkeys(sc["selected"], "selected") | dict.fromkeys(sc["reserves"], "reserve")
        if ch["hero"]:
            status[ch["hero"]] = "hero"
    status |= {i: role for i, role in ((plan.closer, "closer"), (plan.cover, "cover")) if i}
    in_pool, in_trip = {it["id"]: it for it in cand.pool}, {it["id"]: it for it in trip.photos}
    out = []
    for a in cand.assets:
        i = a["id"]
        chapter, scene = place_of.get(i, (None, None))
        it = in_trip.get(i, {})
        out.append(
            {
                "id": i,
                "ts": a["ts"],
                "aspect": round(a["width"] / a["height"], 4),
                "status": status.get(i, "discarded"),
                "chapter": chapter,
                "scene": scene,
                "override": cand.overrides.get(i),
                "reasons": cand.reasons[i],
                "score": cand.scores[i],
                "shot": in_pool[i]["shot"] if i in in_pool else None,
                "dup_group": cand.dup_of.get(i),
                "geo": it.get("geo"),
                "gps_inferred": it.get("gps_inferred", False),
                "sequence": it.get("sequence", False),
            }
        )
    return out
