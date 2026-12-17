"""Qué paradas lleva cada mapa."""

from __future__ import annotations

from resumen.album.texts.content import clean_place, fold_label, scene_label

from .defaults import DEFAULTS


def trip_stops(chapters: list[dict]) -> list[dict]:
    """Paradas del mapa general: un punto por capítulo (destino) en orden de visita.

    Con un solo destino, el mapa general de un punto no dice nada: se usan sus escenas.
    """
    stops = [
        {
            "lat": c["center"]["lat"],
            "lon": c["center"]["lon"],
            "label": clean_place(c.get("name")),
            "emphasis": True,
            "weight": float(c.get("n_candidates") or 0),
        }
        for c in chapters
        if c.get("center")
    ]
    if len({(round(s["lat"], 3), round(s["lon"], 3)) for s in stops}) <= 1 and len(chapters) == 1:
        return chapter_stops(chapters[0])
    return stops


def chapter_map_stops(chapter: dict, min_labeled: int = 2) -> list[dict]:
    """Paradas del mapa de apertura, o [] si no merece mapa: hacen falta al menos
    `min_labeled` lugares distintos con nombre (dos puntos sin rótulo no dicen nada)."""
    stops = chapter_stops(chapter)
    return stops if labeled_places(stops) >= min_labeled else []


def labeled_places(stops: list[dict]) -> int:
    """Lugares distintos (a ~100 m) con nombre entre las paradas."""
    return len({(round(s["lat"], 3), round(s["lon"], 3)) for s in stops if s.get("label")})


def destination_stop(trip: dict, stops: list[dict]) -> list[dict]:
    """El destino de un viaje de un solo destino como única parada destacada (su nombre en la
    serif de los destinos), en el centro de sus escenas ponderado por fotos. Un punto solo se
    dibuja centrado en la caja, así que la posición exacta no se ve."""
    name = next((clean_place(r) for r in trip.get("route") or [] if clean_place(r)), None) or clean_place(
        trip.get("title")
    )
    stops = [s for s in stops if s.get("lat") is not None and s.get("lon") is not None]
    if not stops:
        return []
    weights = [max(float(s.get("weight") or 0.0), 1e-9) for s in stops]
    total = sum(weights)
    return [
        {
            "lat": sum(s["lat"] * w for s, w in zip(stops, weights)) / total,
            "lon": sum(s["lon"] * w for s, w in zip(stops, weights)) / total,
            "label": name,
            "emphasis": True,
            "weight": total,
        }
    ]


def has_chapter_map(chapter: dict, map_cfg: dict | None = None) -> bool:
    """¿Lleva mapa la apertura de este capítulo? Para elegir maqueta antes de componer:
    con mapa («opening-text-map») o solo texto («opening-text»), y no dejar un hueco vacío."""
    return bool(chapter_map_stops(chapter, {**DEFAULTS, **(map_cfg or {})}["min_stops"]))


def chapter_stops(chapter: dict) -> list[dict]:
    """Paradas del mapa de un capítulo: sus escenas con nombre propio, en orden.

    Las escenas «en ruta» (paradas de camino a cientos de km) se quedan fuera: aplastarían
    el mapa del destino en un rincón. Las genéricas van como punto sin rótulo.
    """
    out = []
    for sc in chapter.get("scenes") or []:
        if not sc.get("center") or sc.get("kind") == "transit":
            continue
        label = scene_label(sc)
        if label and fold_label(label) == fold_label(chapter.get("name")):
            label = None
        out.append(
            {
                "lat": sc["center"]["lat"],
                "lon": sc["center"]["lon"],
                "label": label,
                "emphasis": False,
                "weight": float(sc.get("n_candidates") or 0),
            }
        )
    return out
