"""Rótulos sin choques."""

from __future__ import annotations

from resumen.album.texts.typesetter import Typesetter

from .geometry import Box
from .projection import MapPlace, Projection, project, projection_of
from .route import RouteMode, boxes_overlap, route_legs, route_under, self_crossings

# Posiciones de etiqueta: (nombre, coste de preferencia). A la derecha y a media altura es lo
# más legible; luego a la izquierda, las diagonales, encima y debajo.
POSITIONS = (
    ("right", 0.0),
    ("left", 0.25),
    ("top_right", 0.5),
    ("bottom_right", 0.55),
    ("top_left", 0.6),
    ("bottom_left", 0.65),
    ("top", 0.7),
    ("bottom", 0.75),
)
# Un único punto centrado: el nombre debajo, centrado (composición simétrica).
POSITIONS_SINGLE = (("bottom", 0.0), ("top", 0.1), ("right", 0.3), ("left", 0.4))


def _pad(b: Box, p: float) -> Box:
    return (b[0] - p, b[1] - p, b[2] + p, b[3] + p)


def _candidate(
    pos: str, p: MapPlace, ink: tuple[float, float, float, float], adv: float, cap: float, gap: float
) -> tuple[float, float, str, Box]:
    """(x, y de la línea base, anchor, caja de tinta) de una etiqueta en la posición dada."""
    x0, y0, x1, y1 = ink
    d = p.r + gap
    dd = d * 0.72  # diagonales: la esquina de la etiqueta a 45° del punto
    if pos in ("right", "left"):
        by = p.y + cap / 2
        if pos == "right":
            bx = p.x + d - x0
            return bx, by, "start", (bx + x0, by + y0, bx + x1, by + y1)
        bx = p.x - d - (x1 - adv)
        return bx, by, "end", (bx - adv + x0, by + y0, bx - adv + x1, by + y1)
    if pos in ("top", "bottom"):
        by = p.y - d - y1 if pos == "top" else p.y + d - y0
        bx = p.x
        return bx, by, "middle", (bx - adv / 2 + x0, by + y0, bx - adv / 2 + x1, by + y1)
    up = pos.startswith("top")
    by = p.y - dd - y1 if up else p.y + dd - y0
    if pos.endswith("right"):
        bx = p.x + dd - x0
        return bx, by, "start", (bx + x0, by + y0, bx + x1, by + y1)
    bx = p.x - dd - (x1 - adv)
    return bx, by, "end", (bx - adv + x0, by + y0, bx - adv + x1, by + y1)


class _Crowd:
    """Lo que un rótulo no debe tapar: los puntos, los rótulos ya puestos y, si puede ser, la ruta."""

    def __init__(self, places: list[MapPlace], legs: list, w: float, h: float, cfg: dict, k: float):
        self.dots: list[Box] = [(p.x - p.r, p.y - p.r, p.x + p.r, p.y + p.r) for p in places]
        self.placed: list[Box] = []
        self.legs, self.w, self.h = legs, w, h
        self.pad, self.clear = cfg["label_pad_mm"] * k, cfg["label_clear_mm"] * k
        self.route_cost, self.crowd_cost = cfg["route_cost_mm"], cfg["crowd_cost"]

    def cost(self, box: Box, own: int, preference: float) -> float | None:
        """Coste de poner ahí el rótulo del punto `own`; None si no puede ser."""
        if box[0] < 0 or box[1] < 0 or box[2] > self.w or box[3] > self.h:
            return None
        # Su propio punto no cuenta: cada posición ya deja sitio hasta él, y comparar la caja
        # holgada con el cuadrado que envuelve el punto vetaba las diagonales de los
        # destinos (radio grande) aunque la etiqueta no lo tocara.
        others = [*(d for j, d in enumerate(self.dots) if j != own), *self.placed]
        padded, roomy = _pad(box, self.pad), _pad(box, self.clear)
        if any(boxes_overlap(padded, o) for o in others):
            return None
        near = sum(boxes_overlap(roomy, o) for o in others)
        return preference + self.route_cost * route_under(padded, self.legs) + self.crowd_cost * near


def place_labels(
    places: list[MapPlace],
    seq: list[int],
    w: float,
    h: float,
    ts: Typesetter,
    cfg: dict,
    label_style: str,
    shrink: float,
    route: RouteMode,
) -> tuple[dict, float, Projection]:
    """Una composición a la escala `shrink`: (geometría, peso de las etiquetas omitidas, proyección)."""
    k = ts.scale
    for p in places:
        p.r = cfg["emphasis_r_mm" if p.emphasis else "point_r_mm" if p.label else "minor_r_mm"] * k
    margin = max(cfg["margin_mm"] * k + cfg["margin_frac"] * min(w, h), max(p.r for p in places))
    scale = project(places, w, h, margin, cfg["min_span_km"], shrink)
    legs = route_legs(places, seq, w, h, cfg, k) if route else []
    if route == "auto" and self_crossings(legs, limit=1):
        legs = []
    crowd = _Crowd(places, legs, w, h, cfg, k)

    labels, omitted, seen = [], 0.0, set()
    for idx, p in sorted(enumerate(places), key=lambda e: (not e[1].emphasis, -e[1].weight, e[1].order)):
        style = cfg["emphasis_style"] if p.emphasis else label_style
        text = ts.cased(p.label, style) if p.label else ""
        if not text or text in seen:  # el mismo nombre en dos sitios: basta una vez
            continue
        label = _place_one(p, idx, text, style, crowd, ts, cfg["label_gap_mm"] * k)
        if label is None:
            omitted += 10.0 if p.emphasis else 1.0 + 0.01 * p.weight
            continue
        seen.add(text)
        labels.append(label)
    geom = {
        "polylines": [[(round(x, 2), round(y, 2)) for x, y in leg] for leg in legs],
        "points": [
            {"x": round(p.x, 2), "y": round(p.y, 2), "r": round(p.r, 3), "emphasis": p.emphasis}
            for p in sorted(places, key=lambda q: q.order)
        ],
        "labels": labels,
    }
    return geom, omitted, projection_of(places, scale)


def _place_one(p: MapPlace, idx: int, text: str, style: str, crowd: _Crowd, ts: Typesetter, gap: float) -> dict | None:
    """`MapLabel` en la mejor posición alrededor del punto (y la apunta), o None si no cabe en ninguna."""
    st, size = ts.style(style), ts.size(style)
    font, weight = st["font"], st["weight"]
    adv = ts.measure(text, font, size, weight)[0]
    ink = ts.ink_box(text, font, size, weight)
    cap = ts.metrics(font, size, weight)[2]
    best = None
    for pos, pref in POSITIONS_SINGLE if len(crowd.dots) == 1 else POSITIONS:
        x, y, anchor, box = _candidate(pos, p, ink, adv, cap, gap)
        cost = crowd.cost(box, idx, pref)
        if cost is not None and (best is None or cost < best[0]):
            best = (cost, x, y, anchor, box)
    if best is None:
        return None
    _, x, y, anchor, box = best
    crowd.placed.append(box)
    return {
        "x": round(x, 2),
        "y": round(y, 2),
        "text": text,
        "anchor": anchor,
        "size_pt": round(size, 2),
        "font": font,
        "weight": ts.weight_for(font, weight),
        "color": ts.color(st["color"]),
    }
