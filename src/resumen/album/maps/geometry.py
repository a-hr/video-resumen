"""Recortar y simplificar líneas y polígonos."""

from __future__ import annotations

import math

import numpy as np

Box = tuple[float, float, float, float]  # x0, y0, x1, y1


def clip_line(p: np.ndarray, box: Box) -> list[np.ndarray]:
    """Trozos de una línea que pasan por la caja (sin cortar en el borde: de eso se encarga el dibujo)."""
    a, b = p[:-1], p[1:]
    hit = ((np.maximum(a, b) >= box[:2]) & (np.minimum(a, b) <= box[2:])).all(1)
    if hit.all():
        return [p]
    edge = np.flatnonzero(np.diff(np.concatenate([[False], hit, [False]]).astype(int)))
    return [p[s : e + 1] for s, e in zip(edge[::2], edge[1::2])]


def thin_line(p: np.ndarray, tol: float) -> np.ndarray:
    """Línea abierta sin los puntos que se apartan menos de `tol` (mm)."""
    return p if len(p) < 3 else p[_kept(p, [(0, len(p) - 1)], tol)]


def clip_ring(ring: np.ndarray, box: Box) -> np.ndarray:
    """Anillo recortado a una caja (Sutherland–Hodgman)."""
    for axis, limit, sign in ((0, box[0], 1), (0, box[2], -1), (1, box[1], 1), (1, box[3], -1)):
        if len(ring) < 3:
            return ring[:0]
        d = (ring[:, axis] - limit) * sign  # ≥ 0: dentro
        nxt, dn = np.roll(ring, -1, axis=0), np.roll(d, -1)
        out = []
        cross = (d >= 0) != (dn >= 0)
        for p, q, a, b, x in zip(ring, nxt, d, dn, cross):
            if a >= 0:
                out.append(p)
            if x:
                c = p + (q - p) * (a / (a - b))
                c[axis] = limit
                out.append(c)
        ring = np.array(out).reshape(-1, 2)
    return ring


def thin(ring: np.ndarray, tol: float) -> np.ndarray:
    """Como `thin_line`, para un anillo cerrado: se parte en dos por su punto más lejano."""
    if len(ring) < 5:
        return ring
    far = int(np.argmax(((ring - ring[0]) ** 2).sum(1)))
    closed = np.vstack([ring, ring[:1]])
    return ring[_kept(closed, [(0, far), (far, len(ring))], tol)[:-1]]


def _kept(p: np.ndarray, spans: list[tuple[int, int]], tol: float) -> np.ndarray:
    """Douglas–Peucker: qué puntos hacen falta en esos tramos (sus extremos, siempre)."""
    keep = np.zeros(len(p), dtype=bool)
    keep[[i for span in spans for i in span]] = True
    stack = list(spans)
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        v, w = p[b] - p[a], p[a + 1 : b] - p[a]
        n = math.hypot(*v)
        d = np.abs(v[0] * w[:, 1] - v[1] * w[:, 0]) / n if n > 1e-9 else np.hypot(w[:, 0], w[:, 1])
        k = int(np.argmax(d))
        if d[k] > tol:
            k += a + 1
            keep[k] = True
            stack += [(a, k), (k, b)]
    return keep


def ring_area(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)
