"""Mapa completo para album.json. Con plano de ciudad, descarga y escribe ficheros (ver `cityplan`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from resumen.album.geometry.spec import Rect
from resumen.album.models import MapElement
from resumen.album.texts.typesetter import Typesetter
from resumen.core.paths import rel

from .cityplan import draw
from .coast import Land, land_shapes
from .defaults import DEFAULTS
from .labels import place_labels
from .projection import Projection, merge_stops
from .route import RouteMode


def route_map(
    stops: list[dict],
    w_mm: float,
    h_mm: float,
    ts: Typesetter,
    cfg: dict | None = None,
    *,
    label_style: str = "map_label",
    route: RouteMode = True,
) -> dict:
    """Geometría de un mapa de ruta en una caja de `w_mm` × `h_mm`.

    `stops`: [{lat, lon, label, emphasis, weight?}] en orden de visita (`weight` = importancia
    para quedarse con la etiqueta si no caben todas; p. ej. nº de fotos). Las destacadas usan
    el estilo `emphasis_style` de la config; el resto, `label_style`. `route`: True une las
    paradas en orden, False solo puntos y nombres, "auto" une solo si la ruta no se cruza.
    Devuelve {polylines, points, labels} en mm relativos a la caja (campos de `MapElement`),
    los puntos en orden de primera visita. Determinista.
    """
    return _compose(stops, w_mm, h_mm, ts, cfg, label_style, route)[0]


def _compose(
    stops: list[dict], w_mm: float, h_mm: float, ts: Typesetter, cfg: dict | None, label_style: str, route: RouteMode
) -> tuple[dict, Projection | None]:
    """`route_map` y la proyección con la que se ha dibujado (None si no hay mapa)."""
    cfg = {**DEFAULTS, **(cfg or {})}
    places, seq = merge_stops(stops, cfg["same_place_km"])
    biggest = max((cfg["emphasis_r_mm"] if p.emphasis else cfg["point_r_mm"]) for p in places) if places else 0
    if not places or min(w_mm, h_mm) < 2 * biggest * ts.scale + 1e-6:  # ni un punto cabe: sin mapa
        return {"polylines": [], "points": [], "labels": []}, None
    best = None
    for shrink in cfg["shrink"]:
        geom, omitted, proj = place_labels(places, seq, w_mm, h_mm, ts, cfg, label_style, shrink, route)
        if omitted == 0:
            return geom, proj
        if best is None or omitted < best[1] - 1e-9:
            best = (geom, omitted, proj)
    return best[0], best[2]


def map_element(
    ts: Typesetter,
    id: str,
    pages: list[int],
    rect: Rect,
    stops: list[dict],
    cfg: dict | None = None,
    *,
    label_style: str = "map_label",
    route: RouteMode = True,
    land: Land | None = None,
    page_box: Rect | None = None,
    city_dir: Path | None = None,
    panel: Rect | None = None,
    log: Callable[[str], None] = lambda _: None,
) -> dict:
    """`MapElement` (dict validado) para una caja en coordenadas de pliego.

    Con `land` y `page_box` (la página con su sangrado, [x, y, w, h] de pliego) dibuja la costa
    detrás del mapa, hasta los bordes de la página. Con `panel` (caja de pliego) y `city_dir`
    (dónde guardarlo), el plano de la ciudad llena esa caja.
    """
    cfg = {**DEFAULTS, **(cfg or {})}
    with_city = bool(panel and city_dir and cfg["city"]["enabled"])
    if with_city:
        cfg |= cfg["city"]["marks"]  # sobre el plano, puntos y ruta con más presencia
    geom, proj = _compose(stops, rect[2], rect[3], ts, cfg, label_style, route)
    k, dash = ts.scale, cfg["dash_mm"]
    base = _city_base(proj, rect, panel, city_dir, cfg, k, log) if with_city and proj else None
    el = MapElement(
        id=id,
        pages=pages,
        rect=tuple(round(v, 3) for v in rect),
        **geom,
        stroke=ts.color(cfg["stroke"]),
        stroke_mm=round(cfg["stroke_mm"] * k, 3),
        dash_mm=(round(dash[0] * k, 3), round(dash[1] * k, 3)) if dash else None,
        fill=ts.color(cfg["fill"]),
        land=_coast(land, proj, rect, page_box, cfg, k) if land is not None and page_box and proj else [],
        land_fill=ts.color(cfg["land_fill"]),
        land_stroke=ts.color(cfg["land_stroke"]),
        land_stroke_mm=round(cfg["land_stroke_mm"] * k, 3),
        base=base,
        halo_mm=round(cfg["city"]["halo_mm"] * k, 3) if base else 0.0,
    )
    return el.model_dump()


def _coast(land: Land, proj: Projection, rect: Rect, page_box: Rect, cfg: dict, k: float) -> list:
    """Tierra a la vista en la página, en mm desde el mapa."""
    if not cfg["coast"] or proj.mm_per_km > cfg["coast_max_mm_per_km"] * k:
        return []
    x, y = page_box[0] - rect[0], page_box[1] - rect[1]
    box = (x, y, x + page_box[2], y + page_box[3])
    return land_shapes(
        land,
        proj.to_mm,
        proj.window(box),
        box,
        tol=cfg["coast_detail_mm"],
        min_area=cfg["coast_min_area_mm2"],
        max_cover=cfg["coast_max_cover"],
    )


def _city_base(
    proj: Projection, rect: Rect, panel: Rect, folder: Path, cfg: dict, k: float, log: Callable[[str], None]
) -> dict | None:
    """`CityBase`: el plano de la ciudad que llena `panel`."""
    dx, dy = rect[0] - panel[0], rect[1] - panel[1]
    got = draw(
        folder,
        proj.window((-dx, -dy, panel[2] - dx, panel[3] - dy)),
        lambda p: proj.to_mm(p) + (dx, dy),
        (round(panel[2], 3), round(panel[3], 3)),
        proj.mm_per_km,
        cfg["city"],
        k,
        log,
        keep=cfg["city_keep"],
        retry_s=cfg["city_retry_s"],
    )
    if got is None:
        return None
    return {
        "rect": tuple(round(v, 3) for v in panel),
        "svg": rel(got.svg),
        "data": rel(got.data),
        "ground": cfg["city"]["ground"],
    }
