"""La ventana de recorte, sus ppp efectivos y las zonas normalizadas del hueco."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from resumen.album.geometry.spec import Rect
from resumen.album.geometry.units import MM_PER_INCH

from .settings import EPS, Band, config


@dataclass(frozen=True)
class Crop:
    rect: Rect  # x, y, w, h normalizado sobre la imagen orientada
    kept: float  # área de la foto que se ve (1 = entera)
    saliency_kept: float  # masa de saliencia dentro (0–1; 1 si no hay saliencia)
    faces_cut: int  # caras importantes cortadas, fuera o sin el aire mínimo (dentro de `safe`)
    faces_in_band: int  # caras importantes visibles dentro de la franja del pliegue
    cost: float  # coste del recorte (≥ 0; pesos en cfg)
    quad: tuple | None = None  # encuadre girado: esquinas del hueco sobre la foto (`framing`); `rect` las envuelve


def norm_band(band: Band | None) -> Band | None:
    if band is None:
        return None
    b0, b1 = max(0.0, float(band[0])), min(1.0, float(band[1]))
    return (b0, b1) if b1 - b0 > EPS else None


def norm_safe(safe: Sequence[float] | None) -> Rect | None:
    """Zona segura del hueco recortada a [0, 1]; None si es el hueco entero (o no es válida)."""
    if safe is None:
        return None
    x0, y0 = max(0.0, float(safe[0])), max(0.0, float(safe[1]))
    x1, y1 = min(1.0, float(safe[0]) + float(safe[2])), min(1.0, float(safe[1]) + float(safe[3]))
    if x1 - x0 <= EPS or y1 - y0 <= EPS:
        raise ValueError(f"Zona segura vacía: {safe}")
    if x0 <= EPS and y0 <= EPS and x1 >= 1 - EPS and y1 >= 1 - EPS:
        return None
    return (x0, y0, x1 - x0, y1 - y0)


def round_zone(zone: Sequence[float] | None) -> tuple[float, ...] | None:
    return tuple(round(v, 3) for v in zone) if zone else None


def base_window(img_w: int, img_h: int, aspect: float) -> tuple[float, float]:
    """Ventana normalizada más grande con aspecto `aspect` (en píxeles) dentro de la foto."""
    if not aspect > 0 or not np.isfinite(aspect):
        raise ValueError(f"Aspecto no válido: {aspect}")
    ratio = aspect / (img_w / img_h)
    if abs(ratio - 1) < 1e-9:
        return 1.0, 1.0
    return (1.0, 1 / ratio) if ratio > 1 else (ratio, 1.0)


def clean_rect(x: float, y: float, w: float, h: float) -> Rect:
    """Rectángulo dentro de [0, 1] (sin restos de coma flotante en los bordes)."""
    w, h = min(1.0, float(w)), min(1.0, float(h))
    x = min(max(0.0, float(x)), 1.0 - w)
    y = min(max(0.0, float(y)), 1.0 - h)
    return (x, y, w, h)


def effective_dpi(crop_rect: Sequence[float], img_w: int, img_h: int, w_mm: float, h_mm: float) -> float:
    """Resolución impresa de un recorte en un marco de w_mm × h_mm: la peor de los dos ejes."""
    if w_mm <= 0 or h_mm <= 0:
        raise ValueError(f"Marco no válido: {w_mm}×{h_mm} mm")
    _, _, cw, ch = crop_rect
    return min(cw * img_w * MM_PER_INCH / w_mm, ch * img_h * MM_PER_INCH / h_mm)


def refit(crop: Crop, img_w: int, img_h: int, aspect: float, cfg: Mapping[str, Any] | None = None) -> Crop:
    """Ajusta un recorte a un aspecto casi igual encogiendo la ventana alrededor de su centro.

    Para pasar del aspecto redondeado de la caché al exacto del hueco: el cambio es de décimas
    de milímetro y así el motor de salida nunca deforma la imagen.
    """
    if not aspect > 0 or not np.isfinite(aspect):
        raise ValueError(f"Aspecto no válido: {aspect}")
    x, y, w, h = crop.rect
    cur = (w * img_w) / (h * img_h)
    if abs(aspect / cur - 1) < 1e-12:
        return crop
    if aspect > cur:  # más apaisado: se baja el alto
        nh = w * img_w / (aspect * img_h)
        y, h = y + (h - nh) / 2, nh
    else:  # más vertical: se estrecha
        nw = aspect * h * img_h / img_w
        x, w = x + (w - nw) / 2, nw
    kept = w * h
    c = config(cfg)
    return replace(
        crop, rect=clean_rect(x, y, w, h), kept=kept, cost=crop.cost + c["w_loss"] * max(0.0, crop.kept - kept)
    )
