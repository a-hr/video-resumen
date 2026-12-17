"""Saliencia inventada y medidas sobre un recorte."""

import random

import numpy as np

from resumen.album.crop.settings import DEFAULTS
from resumen.album.crop.window import Crop

CFG = dict(DEFAULTS)


def sal_grid(x0: float, y0: float, x1: float, y1: float, n: int = 16, floor: float = 0.0) -> dict:
    """Saliencia sintética: masa uniforme en [x0, x1] × [y0, y1] (normalizado) sobre un fondo."""
    g = np.full((n, n), floor)
    c = (np.arange(n) + 0.5) / n
    g[np.ix_((c >= y0) & (c <= y1), (c >= x0) & (c <= x1))] += 1.0
    g /= g.sum()
    return {"grid": g.ravel().tolist()}


def px_aspect(crop: Crop, w: int, h: int) -> float:
    return crop.rect[2] * w / (crop.rect[3] * h)


def inside(face, rect, margin_x=0.0, margin_y=0.0, tol=1e-6) -> bool:
    x, y, w, h = rect
    fx, fy, fw, fh = face[:4]
    return (
        fx - margin_x >= x - tol
        and fy - margin_y >= y - tol
        and fx + fw + margin_x <= x + w + tol
        and fy + fh + margin_y <= y + h + tol
    )


def overlap_x(face, rect) -> float:
    x, _, w, _ = rect
    return max(0.0, min(face[0] + face[2], x + w) - max(face[0], x))


def min_air(face, w: int, h: int, frac: float = CFG["face_air_min"]) -> tuple[float, float]:
    side = max(face[2] * w, face[3] * h)
    return frac * side / w, frac * side / h


def clip_face(f) -> list[float]:
    x0, y0 = max(0.0, f[0]), max(0.0, f[1])
    return [x0, y0, min(1.0, f[0] + f[2]) - x0, min(1.0, f[1] + f[3]) - y0]


def need_box(face, w: int, h: int) -> tuple[float, float, float, float]:
    """Cara con el aire mínimo, sin salir de la foto (lo que el original no tiene no se exige)."""
    f = clip_face(face)
    mx, my = min_air(f, w, h)
    return (max(0.0, f[0] - mx), max(0.0, f[1] - my), min(1.0, f[0] + f[2] + mx), min(1.0, f[1] + f[3] + my))


def eyes_visible(face, rect) -> float:
    """Fracción visible de la franja de los ojos (15–55 % del alto de la caja de la cara)."""
    x, y, w, h = rect
    ex0, ey0 = max(0.0, face[0]), max(0.0, face[1] + 0.15 * face[3])
    ex1, ey1 = min(1.0, face[0] + face[2]), min(1.0, face[1] + 0.55 * face[3])
    area = (ex1 - ex0) * (ey1 - ey0)
    if area <= 0:
        return 1.0
    return (max(0.0, min(ex1, x + w) - max(ex0, x)) * max(0.0, min(ey1, y + h) - max(ey0, y))) / area


def holds(box, rect, tol=1e-6) -> bool:
    x, y, w, h = rect
    return box[0] >= x - tol and box[1] >= y - tol and box[2] <= x + w + tol and box[3] <= y + h + tol


def clean_window_exists(w: int, h: int, faces, aspect: float, band, safe, step: float = 0.001) -> bool:
    """Fuerza bruta independiente del solver: ¿hay alguna ventana (la mayor, sin zoom) con todas
    las caras importantes dentro de la zona segura con su aire mínimo y ninguna en el pliegue?"""
    ratio = aspect / (w / h)
    W, H = (1.0, 1 / ratio) if ratio > 1 else (ratio, 1.0)
    X, Y = np.meshgrid(np.append(np.arange(0, 1 - W, step), 1 - W), np.append(np.arange(0, 1 - H, step), 1 - H))
    X, Y = X.ravel(), Y.ravel()
    sx, sy, sw, sh = safe or (0, 0, 1, 1)
    zx0, zy0, zx1, zy1 = X + sx * W, Y + sy * H, X + (sx + sw) * W, Y + (sy + sh) * H
    ok = np.ones(len(X), dtype=bool)
    for f in faces:
        b = need_box(f, w, h)
        ok &= (b[0] >= zx0 - 1e-9) & (b[1] >= zy0 - 1e-9) & (b[2] <= zx1 + 1e-9) & (b[3] <= zy1 + 1e-9)
        if band:
            cf = clip_face(f)
            ok &= np.minimum(cf[0] + cf[2], X + band[1] * W) - np.maximum(cf[0], X + band[0] * W) <= 1e-6
    return bool(ok.any())


def _random_photo(rng: random.Random) -> tuple[int, int, list, dict | None]:
    w, h = rng.choice([(4032, 3024), (3024, 4032), (5712, 4284), (9564, 3854), (2316, 3088)])
    faces = []
    for _ in range(rng.choice([0, 0, 1, 2, 3, 5])):
        fw = rng.uniform(0.02, 0.3)
        fh = fw * w / h * rng.uniform(0.9, 1.3)
        faces.append([rng.uniform(-0.02, 1 - fw), rng.uniform(0, max(0.0, 1 - fh)), fw, fh, rng.uniform(0.75, 0.99)])
    sal = None
    if rng.random() < 0.8:
        g = np.array([rng.random() ** 3 for _ in range(256)])
        sal = {"grid": (g / g.sum()).tolist()}
    return w, h, faces, sal
