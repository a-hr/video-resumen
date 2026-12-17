"""Trazado de la ruta: arcos, recortes y cruces."""

from __future__ import annotations

import math
from typing import Literal

from .geometry import Box
from .projection import MapPlace

RouteMode = bool | Literal["auto"]


def _arc(a: tuple[float, float], b: tuple[float, float], bend: float, n: int) -> list[tuple[float, float]]:
    """Curva cuadrática de a a b con el control desplazado `bend` × longitud a la izquierda."""
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    cx, cy = (ax + bx) / 2 + dy * bend * 2, (ay + by) / 2 - dx * bend * 2  # flecha ≈ bend × L
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u * u * ax + 2 * u * t * cx + t * t * bx, u * u * ay + 2 * u * t * cy + t * t * by))
    return out


def _trim(poly: list[tuple[float, float]], start: float, end: float) -> list[tuple[float, float]]:
    """La polilínea sin sus primeros `start` mm ni sus últimos `end` mm."""
    cum = [0.0]
    for (x0, y0), (x1, y1) in zip(poly, poly[1:]):
        cum.append(cum[-1] + math.hypot(x1 - x0, y1 - y0))
    total = cum[-1]
    if total <= start + end + 1e-6:
        return []

    def at(s: float) -> tuple[float, float]:
        for i in range(1, len(cum)):
            if cum[i] >= s:
                f = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) or 1.0)
                (x0, y0), (x1, y1) = poly[i - 1], poly[i]
                return (x0 + (x1 - x0) * f, y0 + (y1 - y0) * f)
        return poly[-1]

    lo, hi = start, total - end
    inner = [p for p, s in zip(poly, cum) if lo < s < hi]
    return [at(lo), *inner, at(hi)]


def _inside(pt: tuple[float, float], w: float, h: float, inset: float) -> bool:
    return inset <= pt[0] <= w - inset and inset <= pt[1] <= h - inset


def route_legs(
    places: list[MapPlace], seq: list[int], w: float, h: float, cfg: dict, k: float
) -> list[list[tuple[float, float]]]:
    """Tramos de la ruta (uno por par de paradas consecutivas), combados hacia el lado que no
    se sale de la caja y cortados antes de los puntos."""
    legs = []
    n = int(cfg["curve_samples"])
    for i, j in zip(seq, seq[1:]):
        a, b = places[i], places[j]
        if math.hypot(b.x - a.x, b.y - a.y) < 1e-6:
            continue
        poly = None
        for bend in (cfg["curve"], -cfg["curve"], cfg["curve"] / 2, -cfg["curve"] / 2, 0.0):
            cand = _arc((a.x, a.y), (b.x, b.y), bend, n if bend else 1)
            if all(_inside(p, w, h, 0.5 * k) for p in cand):
                poly = cand
                break
        poly = poly or _arc((a.x, a.y), (b.x, b.y), 0.0, 1)
        gap = cfg["line_gap_mm"] * k
        leg = _trim(poly, a.r + gap, b.r + gap)
        if len(leg) >= 2:
            legs.append(leg)
    return legs


def _clip_length(p: tuple[float, float], q: tuple[float, float], box: Box) -> float:
    """Longitud del segmento p–q dentro de la caja (recorte de Liang–Barsky)."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for d, lo, hi in ((dx, box[0] - x0, box[2] - x0), (dy, box[1] - y0, box[3] - y0)):
        if abs(d) < 1e-12:
            if lo > 0 or hi < 0:
                return 0.0
            continue
        a, b = sorted((lo / d, hi / d))
        t0, t1 = max(t0, a), min(t1, b)
        if t0 >= t1:
            return 0.0
    return (t1 - t0) * math.hypot(dx, dy)


def route_under(box: Box, legs: list[list[tuple[float, float]]]) -> float:
    """mm de ruta que quedarían tapados por una caja (etiqueta)."""
    return sum(_clip_length(a, b, box) for leg in legs for a, b in zip(leg, leg[1:]))


def _segments_cross(p1, p2, q1, q2) -> bool:
    """¿Se cortan los segmentos p1–p2 y q1–q2 (cruce propio, no solo tocarse)?"""

    def orient(a, b, c) -> float:
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
    d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
    return d1 * d2 < 0 and d3 * d4 < 0


def self_crossings(legs: list[list[tuple[float, float]]], limit: int | None = None) -> int:
    """Nº de cruces entre tramos distintos de la ruta (los tramos ya vienen recortados en los
    puntos, así que dos consecutivos solo cuentan si de verdad se cortan). Con `limit` deja
    de contar al llegar a él (para «¿se cruza?» basta 1: con 60 escenas, 3 veces más rápido)."""
    count = 0
    boxes = [
        (min(x for x, _ in leg), min(y for _, y in leg), max(x for x, _ in leg), max(y for _, y in leg)) for leg in legs
    ]
    for i in range(len(legs)):
        for j in range(i + 1, len(legs)):
            if not boxes_overlap(boxes[i], boxes[j]):
                continue
            for a, b in zip(legs[i], legs[i][1:]):
                for c, d in zip(legs[j], legs[j][1:]):
                    if _segments_cross(a, b, c, d):
                        count += 1
                        if limit is not None and count >= limit:
                            return count
    return count


def boxes_overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
