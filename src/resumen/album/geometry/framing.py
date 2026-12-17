"""Encuadres con giro: enderezar, inclinar sobre un eje y voltear (puro).

El hueco es un rectángulo que se apoya sobre la foto. Aquí se calcula su **cuadrilátero**: las
cuatro esquinas del hueco (arriba-izquierda, arriba-derecha, abajo-derecha, abajo-izquierda) en
coordenadas normalizadas de la foto orientada. Con él basta para dibujarla en cualquier sitio:
girada es un rectángulo girado; volteada, las esquinas cambian de sitio; inclinada, un trapecio.

La inclinación es la de una cámara que gira sobre su eje vertical (`yaw`) u horizontal
(`pitch`), con la focal de un gran angular de móvil: es lo que corrige un edificio que «se cae».

`frontend/src/album/framing.ts` es la misma cuenta para el editor: si cambia una, cambia la otra.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np

FOCAL = 0.8  # distancia de la cámara, en diagonales de la foto
MAX_TILT = 30.0  # grados de inclinación: más allá la foto se estira sin gracia
CORNERS = ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))

Quad = tuple[tuple[float, float], ...]


def _offsets(
    s: float, aspect: float, f: float, angle: float, yaw: float, pitch: float, flip_x: bool, flip_y: bool
) -> list[tuple[float, float]]:
    """Esquinas del hueco (de alto `s` px) respecto a su centro, en px de la foto."""
    ca, sa = math.cos(math.radians(-angle)), math.sin(math.radians(-angle))
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    out = []
    for u, v in CORNERS:
        x, y = u * aspect * s * (-1 if flip_x else 1), v * s * (-1 if flip_y else 1)
        x, z = x * cy, x * sy  # sobre el eje vertical
        y, z = y * cp - z * sp, y * sp + z * cp  # sobre el horizontal
        k = f / (f + z)
        x, y = x * k, y * k
        out.append((x * ca - y * sa, x * sa + y * ca))
    return out


def frame_quad(
    aspect: float,
    w: float,
    h: float,
    x: float,
    y: float,
    zoom: float = 1.0,
    angle: float = 0.0,
    yaw: float = 0.0,
    pitch: float = 0.0,
    flip_x: bool = False,
    flip_y: bool = False,
) -> Quad:
    """Cuadrilátero de un hueco de aspecto `aspect` sobre una foto de `w` × `h` px.

    `zoom` = 1 es el mayor hueco que cabe entero en la foto **con esos giros**, así nunca quedan
    esquinas vacías; (x, y), su centro, se corre lo justo para que no se salga.
    """
    diag = math.hypot(w, h)
    f = FOCAL * diag
    args = (aspect, f, angle, yaw, pitch, flip_x, flip_y)

    def fits(s: float) -> bool:
        p = _offsets(s, *args)
        return max(a for a, _ in p) - min(a for a, _ in p) <= w and max(b for _, b in p) - min(b for _, b in p) <= h

    lo, hi = 0.0, 1.4 * diag / math.hypot(aspect, 1.0)
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid)
    p = _offsets(lo / max(1.0, zoom), *args)
    cx = min(max(x * w, -min(a for a, _ in p)), w - max(a for a, _ in p))
    cy = min(max(y * h, -min(b for _, b in p)), h - max(b for _, b in p))
    return tuple((min(max((cx + a) / w, 0.0), 1.0), min(max((cy + b) / h, 0.0), 1.0)) for a, b in p)


def homography(quad: Sequence[Sequence[float]]) -> np.ndarray:
    """Matriz 3×3 que lleva el hueco (0–1, 0–1) a la foto (0–1, 0–1)."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = quad
    dx1, dx2, sx = x1 - x2, x3 - x2, x0 - x1 + x2 - x3
    dy1, dy2, sy = y1 - y2, y3 - y2, y0 - y1 + y2 - y3
    det = dx1 * dy2 - dx2 * dy1
    g, i = (sx * dy2 - dx2 * sy) / det, (dx1 * sy - sx * dy1) / det
    return np.array([[x1 - x0 + g * x1, x3 - x0 + i * x3, x0], [y1 - y0 + g * y1, y3 - y0 + i * y3, y0], [g, i, 1.0]])


def to_frame(quad: Sequence[Sequence[float]], points: np.ndarray) -> np.ndarray:
    """Puntos (N, 2) de la foto en coordenadas del hueco (0–1 dentro)."""
    p = np.column_stack([points, np.ones(len(points))]) @ np.linalg.inv(homography(quad)).T
    return p[:, :2] / p[:, 2:]


def quad_bounds(quad: Sequence[Sequence[float]]) -> tuple[float, float, float, float]:
    """Caja (x, y, w, h) que envuelve el cuadrilátero."""
    xs, ys = [p[0] for p in quad], [p[1] for p in quad]
    return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)


def quad_area(quad: Sequence[Sequence[float]]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(quad, (*quad[1:], quad[0])))) / 2


def quad_px(quad: Sequence[Sequence[float]], w: float, h: float) -> tuple[float, float]:
    """(ancho, alto) en px de la foto del lado más corto de cada par: la resolución que hay."""
    a, b, c, d = [(x * w, y * h) for x, y in quad]
    return min(math.dist(a, b), math.dist(d, c)), min(math.dist(a, d), math.dist(b, c))


def quad_aspect(quad: Sequence[Sequence[float]], w: float, h: float) -> float:
    """Aspecto del hueco que dio este cuadrilátero: deshace la inclinación de `frame_quad`.

    Con la cámara de siempre (focal conocida y eje en el centro del hueco), las dos primeras
    columnas de la homografía son los lados del hueco en el espacio, con su longitud de verdad.
    """
    m = np.diag([w, h, 1.0]) @ homography(quad)
    cx, cy, k = m @ [0.5, 0.5, 1.0]
    f = FOCAL * math.hypot(w, h)
    sides = np.array([[1 / f, 0, -cx / k / f], [0, 1 / f, -cy / k / f], [0, 0, 1]]) @ m[:, :2]
    return float(np.linalg.norm(sides[:, 0]) / np.linalg.norm(sides[:, 1]))


def faces_in(
    quad: Sequence[Sequence[float]], faces: Sequence[Sequence[float]], band: tuple[float, float] | None
) -> tuple[int, int]:
    """(caras que el hueco corta o deja fuera, caras en la franja del pliegue). `faces`: x, y, w, h."""
    cut = folded = 0
    t = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    for x, y, w, h in faces:
        oval = to_frame(quad, np.column_stack([x + w / 2 + w / 2 * np.cos(t), y + h / 2 + h / 2 * np.sin(t)]))
        if oval.min() < -1e-6 or oval.max() > 1 + 1e-6:
            cut += 1
        if band and oval[:, 0].max() > band[0] and oval[:, 0].min() < band[1] and 0 < oval[:, 1].mean() < 1:
            folded += 1
    return cut, folded
