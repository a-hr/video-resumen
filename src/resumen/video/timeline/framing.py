"""Encuadre de cada plano y movimiento Ken Burns."""

from __future__ import annotations

import random


def cover_window(img_w: int, img_h: int, out_w: int, out_h: int) -> tuple[float, float]:
    """Mayor ventana con la proporción de salida que cabe en la imagen (normalizada)."""
    img_ar, out_ar = img_w / img_h, out_w / out_h
    return (out_ar / img_ar, 1.0) if img_ar > out_ar else (1.0, img_ar / out_ar)


def decide_fit(img_w: int, img_h: int, out_w: int, out_h: int, min_keep: float) -> str:
    """cover si al recortar para llenar el cuadro se conserva bastante imagen; si no
    (p. ej. foto horizontal en vídeo vertical), foto entera sobre fondo desenfocado."""
    w, h = cover_window(img_w, img_h, out_w, out_h)
    return "cover" if w * h >= min_keep else "blur_pad"


def faces_focus(faces: list[list[float]]) -> tuple[float, float] | None:
    """Centro de las caras ponderado por tamaño (o None si no hay)."""
    if not faces:
        return None
    wsum = sum(f[2] * f[3] for f in faces)
    x = sum((f[0] + f[2] / 2) * f[2] * f[3] for f in faces) / wsum
    y = sum((f[1] + f[3] / 2) * f[2] * f[3] for f in faces) / wsum
    return round(x, 4), round(y, 4)


def _clamp_center(c: float, size: float) -> float:
    return min(max(c, size / 2), 1 - size / 2)


def _rect(cx: float, cy: float, w: float, h: float) -> tuple[float, float, float, float]:
    cx, cy = _clamp_center(cx, w), _clamp_center(cy, h)
    return (round(cx - w / 2, 4), round(cy - h / 2, 4), round(w, 4), round(h, 4))


def kenburns(
    rng: random.Random,
    img_w: int,
    img_h: int,
    out_w: int,
    out_h: int,
    fit: str,
    focus: tuple[float, float] | None,
    zoom: tuple[float, float],
    zoom_in: bool | None = None,
) -> dict:
    """Ken Burns «clásico»: una ventana R (zoom 1) y otra con zoom DENTRO de R, desplazada
    hacia las caras (o al azar). Zoom-in va de R a la pequeña; zoom-out, al revés.

    Que la pequeña quede dentro de R permite hacerlo con zoompan sin deformar y el paneo
    sale solo (como mucho, el margen que deja el zoom: suave).
    """
    base_w, base_h = cover_window(img_w, img_h, out_w, out_h) if fit == "cover" else (1.0, 1.0)
    z_lo, z_hi = zoom
    z = rng.uniform(z_lo + (z_hi - z_lo) * 0.6, z_hi) / z_lo
    if fit == "blur_pad":  # la foto va entera encima: zoom más leve
        z = 1 + (z - 1) * 0.5
    target = focus or (0.5 + rng.uniform(-0.15, 0.15), 0.45 + rng.uniform(-0.1, 0.1))
    # R: ventana a zoom 1 lo más centrada posible en lo interesante
    R = _rect(target[0], target[1], base_w, base_h) if fit == "cover" else (0.0, 0.0, 1.0, 1.0)
    rx, ry, rw, rh = R
    sw, sh = rw / z, rh / z
    # Ventana pequeña: hacia el foco, sin salirse de R
    cx = min(max(target[0], rx + sw / 2), rx + rw - sw / 2)
    cy = min(max(target[1], ry + sh / 2), ry + rh - sh / 2)
    if fit == "blur_pad" and focus is None:
        cx, cy = rx + rw / 2, ry + rh / 2
    small = (round(cx - sw / 2, 4), round(cy - sh / 2, 4), round(sw, 4), round(sh, 4))
    if zoom_in is None:
        zoom_in = rng.random() < 0.6
    return {"start": R if zoom_in else small, "end": small if zoom_in else R, "easing": "ease_in_out"}


def static_window(img_w: int, img_h: int, out_w: int, out_h: int, fit: str, focus: tuple[float, float] | None) -> dict:
    """Encuadre fijo (clips de vídeo: el movimiento ya lo pone el propio clip)."""
    if fit != "cover":
        return {"start": (0.0, 0.0, 1.0, 1.0), "end": (0.0, 0.0, 1.0, 1.0), "easing": "linear"}
    w, h = cover_window(img_w, img_h, out_w, out_h)
    fx, fy = focus or (0.5, 0.45)
    r = _rect(fx, fy, w, h)
    return {"start": r, "end": r, "easing": "linear"}
