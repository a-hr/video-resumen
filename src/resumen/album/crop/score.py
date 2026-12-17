"""Coste de cada ventana candidata."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from resumen.album.geometry.spec import Rect

from .faces import PhotoZones
from .settings import EPS, Band

# Gravedad de cada fallo con una cara importante, en «caras» (se multiplica por w_face y por la
# importancia de la cara). El orden es deliberado: entera pero con menos aire del mínimo
# [0,5–1] < fuera del todo, cabeza incluida (se pierde a una persona, pero no se ve un trozo)
# < cabeza partida por el borde [1,5–2], peor cuanto más cerca de la mitad (una oreja o un
# mechón en el borde molesta menos que media cara), y +0,5 si además se pierden los ojos.
# Aparte, si de ninguna cara se ven los ojos (al menos `_SHOWN` de su franja), el recorte suma
# `_NOBODY` por cara (ponderada): una foto de gente sin nadie (dos torsos, o solo boca y
# barbilla) es peor que una cara partida por la frente aunque caiga en el pliegue (≤ 2 + 0,5
# con los pesos por defecto); y fuera del todo (1,25 + 1,5) sigue siendo mejor que asomar solo
# un trozo sin ojos (≥ 3,5).
_TIGHT = 0.5
_OUT = 1.25
_SLICE = 1.5
_NO_EYES = 0.5
_NOBODY = 1.5
_SHOWN = 0.5
THIRDS = np.array([1 / 3, 0.5, 2 / 3])


def _coverage(lo: np.ndarray, hi: np.ndarray, n: int) -> np.ndarray:
    """(K, n): fracción de cada celda de la rejilla (en un eje) dentro de [lo, hi]."""
    e = np.arange(n + 1) / n
    return np.clip(np.minimum(hi[:, None], e[1:]) - np.maximum(lo[:, None], e[:-1]), 0.0, None) * n


def _visible(
    box: np.ndarray, area: np.ndarray, x0: np.ndarray, y0: np.ndarray, x1: np.ndarray, y1: np.ndarray
) -> np.ndarray:
    """(K, F): fracción de cada caja (F, 4) dentro de cada ventana (arrays (K, 1))."""
    inter = np.clip(np.minimum(box[:, 2], x1) - np.maximum(box[:, 0], x0), 0.0, None) * np.clip(
        np.minimum(box[:, 3], y1) - np.maximum(box[:, 1], y0), 0.0, None
    )
    return inter / np.maximum(area, EPS)


def _thirds_dist(u: np.ndarray) -> np.ndarray:
    """Distancia de cada posición relativa (0–1) al tercio o centro más cercano."""
    return np.abs(u[:, None] - THIRDS).min(1)


@dataclass(frozen=True)
class Windows:
    """K ventanas candidatas en fracción de la foto: arrays de forma (K,)."""

    x0: np.ndarray
    y0: np.ndarray
    w: np.ndarray
    h: np.ndarray

    @classmethod
    def one(cls, x: float, y: float, w: float, h: float) -> Windows:
        return cls(*(np.array([v]) for v in (x, y, w, h)))

    @property
    def x1(self) -> np.ndarray:
        return self.x0 + self.w

    @property
    def y1(self) -> np.ndarray:
        return self.y0 + self.h

    def free(self, along_x: np.ndarray, along_y: np.ndarray) -> np.ndarray:
        """Suma de lo de cada eje, contando solo aquellos por los que la ventana se puede mover."""
        return np.where((1 - self.w) > EPS, along_x, 0.0) + np.where((1 - self.h) > EPS, along_y, 0.0)


@dataclass(frozen=True)
class FaceTerms:
    """Cómo quedan las caras importantes en cada ventana, sin los pesos de la config."""

    lost: np.ndarray  # cortadas o fuera, ponderado por importancia
    air: np.ndarray  # aire deseable que falta (0–1)
    body: np.ndarray  # parte de los cuerpos fuera (0–1)
    fold: np.ndarray  # en el pliegue, ponderado por importancia
    cut: np.ndarray  # nº de cortadas
    folded: np.ndarray  # nº en el pliegue


def score_windows(
    ph: PhotoZones, win: Windows, band: Band | None, safe: Rect | None, c: Mapping[str, Any]
) -> dict[str, np.ndarray]:
    """Coste y medidas de K ventanas a la vez (arrays de forma (K,))."""
    kept = win.w * win.h
    # Desempate: lo más cerca posible de la posición natural en el eje libre.
    prior = win.free(
        np.abs(win.x0 / np.maximum(1 - win.w, EPS) - 0.5),
        np.abs(win.y0 / np.maximum(1 - win.h, EPS) - c["center_y"]),
    )
    sal, comp = _saliency(ph, win)
    if len(ph.faces):
        f = _faces(ph, win, band, safe)
        u, v = (ph.center[0] - win.x0) / win.w, (ph.center[1] - win.y0) / win.h
        comp = win.free(_thirds_dist(u), np.abs(v - c["face_y"]))
    else:
        zero, none = np.zeros(len(kept)), np.zeros(len(kept), dtype=int)
        f = FaceTerms(zero, zero, zero, zero, none, none)
    cost = (
        c["w_loss"] * (1 - kept)
        + c["w_sal"] * (1 - sal)
        + c["w_face"] * f.lost
        + c["w_air"] * f.air
        + c["w_body"] * f.body
        + c["w_band"] * f.fold
        + c["w_comp"] * comp
        + c["w_center"] * prior
    )
    return {"cost": cost, "kept": kept, "sal": sal, "cut": f.cut, "in_band": f.folded}


def _saliency(ph: PhotoZones, win: Windows) -> tuple[np.ndarray, np.ndarray]:
    """Masa de saliencia dentro y, si no hay caras que manden, lo lejos que cae su centro de un
    tercio o del centro."""
    K = len(win.x0)
    if ph.grid is None:
        return np.ones(K), np.zeros(K)
    n = ph.grid.shape[0]
    ox, oy = _coverage(win.x0, win.x1, n), _coverage(win.y0, win.y1, n)
    by_col = (oy @ ph.grid) * ox  # masa dentro, por columna
    sal, comp = by_col.sum(1), np.zeros(K)
    if ph.center is None:
        mid = (np.arange(n) + 0.5) / n
        mass = np.maximum(sal, EPS)
        u = ((by_col @ mid) / mass - win.x0) / win.w
        v = ((((ox @ ph.grid.T) * oy) @ mid) / mass - win.y0) / win.h
        comp = win.free(_thirds_dist(u), _thirds_dist(v))
    return np.clip(sal, 0.0, 1.0), comp


def _faces(ph: PhotoZones, win: Windows, band: Band | None, safe: Rect | None) -> FaceTerms:
    # Las caras se miden contra la zona segura de cada ventana (la ventana entera si no hay).
    sx0, sy0, sw, sh = safe or (0.0, 0.0, 1.0, 1.0)
    x0, y0 = (win.x0 + sx0 * win.w)[:, None], (win.y0 + sy0 * win.h)[:, None]
    x1, y1 = x0 + (sw * win.w)[:, None], y0 + (sh * win.h)[:, None]
    seen = _visible(ph.faces, ph.area, x0, y0, x1, y1)
    head = _visible(ph.head, ph.head_area, x0, y0, x1, y1)
    # Ojos a la vista (si la foto ya no los tiene, cuenta la cara entera).
    eyes = np.where(ph.eyes_area > EPS, _visible(ph.eyes, ph.eyes_area, x0, y0, x1, y1), seen)
    fx0, fy0, fx1, fy1 = (ph.faces[:, i] for i in range(4))
    room = np.stack([fx0 - x0, fy0 - y0, x1 - fx1, y1 - fy1], axis=2)  # (K, F, 4)
    no_min = _missing_air(room, ph.air_min)
    hard = np.select(
        [no_min <= 0, seen >= 1 - 1e-6, head <= 1e-6],
        [0.0, _TIGHT + 0.5 * no_min, _OUT],
        default=_SLICE + 0.5 * (1 - np.abs(2 * head - 1)) + _NO_EYES * (1 - eyes),
    )
    nobody = np.where((eyes >= _SHOWN).any(1), 0.0, _NOBODY * float(ph.imp.sum()))
    # El cuerpo puede ir al sangrado: se mide contra la ventana entera.
    body = _visible(ph.body, ph.body_area, win.x0[:, None], win.y0[:, None], win.x1[:, None], win.y1[:, None])
    fold, folded = np.zeros(len(win.x0)), np.zeros(len(win.x0), dtype=int)
    if band:
        bx0, bx1 = win.x0[:, None] + band[0] * win.w[:, None], win.x0[:, None] + band[1] * win.w[:, None]
        ov = np.clip(np.minimum(fx1, bx1) - np.maximum(fx0, bx0), 0.0, None) / np.maximum(fx1 - fx0, EPS)
        hit = (seen > 1e-6) & (ov > 1e-6)
        fold = (np.where(hit, 0.5 + 0.5 * np.minimum(ov, 1.0), 0.0) * ph.imp).sum(1)
        folded = hit.sum(1)
    # Los términos suaves van como media ponderada por importancia (0–1), para que una foto de
    # grupo no pese más que un retrato al compararlas entre huecos.
    weight = ph.imp / ph.imp.sum()
    return FaceTerms(
        lost=(hard * ph.imp).sum(1) + nobody,
        air=_missing_air(room, ph.air) @ weight,
        body=np.where(ph.body_area > EPS, 1.0 - body, 0.0) @ weight,
        fold=fold,
        cut=(hard > 0).sum(1),
        folded=folded,
    )


def _missing_air(room: np.ndarray, need: np.ndarray) -> np.ndarray:
    """(K, F): falta relativa de aire en el peor lado (0 = suficiente, 1 = nada)."""
    short = (need - room - EPS) / np.maximum(need, EPS)
    return np.where(need > EPS, np.clip(short, 0.0, 1.0), (room < -EPS).astype(float)).max(2)
