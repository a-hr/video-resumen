"""Caras que cuentan al recortar y el aire que necesitan."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from .settings import EPS, config

# Franja de los ojos dentro de la caja de YuNet (de cejas a barbilla), en fracción de su alto:
# las cejas arriba, los ojos hacia el 35–40 %, la punta de la nariz hacia el 60 %.
_EYES = (0.15, 0.55)


# --- caras ---------------------------------------------------------------------------


def _clip_face(f: Sequence[float]) -> tuple[float, float, float, float]:
    """Caja de la cara (x0, y0, x1, y1) recortada a la foto (el detector puede salirse un poco)."""
    x0, y0 = max(0.0, float(f[0])), max(0.0, float(f[1]))
    x1, y1 = min(1.0, float(f[0]) + float(f[2])), min(1.0, float(f[1]) + float(f[3]))
    return x0, y0, max(x0, x1), max(y0, y1)


def significant_faces(
    faces: Iterable[Sequence[float]] | None, cfg: Mapping[str, Any] | None = None
) -> list[list[float]]:
    """Caras que mandan en el recorte, en el orden recibido.

    Importante = confianza ≥ `face_min_score`, área ≥ `face_min_area` de la foto **y** ≥
    `face_rel_area` de la mayor. Así un retrato no se condiciona por los turistas del fondo,
    pero en una foto de grupo cuentan todos. Una cara que toca el borde de la foto (a menos de
    `face_edge_gap`) necesita además `face_edge_area`: si el propio encuadre ya la corta y es
    pequeña, es alguien que pasaba (y no se mide contra ella el tamaño de las demás); la de
    quien hace el selfie, grande, sí cuenta. Caras como [x, y, w, h, conf] normalizadas.
    """
    c = config(cfg)
    gap = float(c["face_edge_gap"])
    clean: list[tuple[list[float], float]] = []
    for f in faces if faces is not None else ():  # `or []` fallaría con un array de numpy
        if len(f) >= 5 and float(f[4]) < c["face_min_score"]:
            continue
        x0, y0, x1, y1 = _clip_face(f)
        area = (x1 - x0) * (y1 - y0)
        touches = min(x0, y0, 1.0 - x1, 1.0 - y1) < gap
        if area <= 0 or (touches and area < c["face_edge_area"] - EPS):
            continue
        clean.append((list(f), area))
    if not clean:
        return []
    biggest = max(a for _, a in clean)
    floor = max(c["face_min_area"], c["face_rel_area"] * biggest)
    return [f for f, a in clean if a >= floor - EPS]


# --- preparación por foto ---------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class PhotoZones:
    """Lo que el recorte necesita de una foto, ya en arrays (se prepara una vez por foto)."""

    w: int
    h: int
    faces: np.ndarray  # (F, 4) x0, y0, x1, y1 de las caras importantes
    area: np.ndarray  # (F,) área de cada cara (normalizada)
    imp: np.ndarray  # (F,) importancia: √(área / área de la mayor), la mayor = 1
    air: np.ndarray  # (F, 4) aire deseado por lado (izq., arriba, der., abajo), hasta el borde de la foto
    air_min: np.ndarray  # (F, 4) aire mínimo por lado (≤ deseado)
    head: np.ndarray  # (F, 4) cabeza: cara + aire deseado a los lados y arriba (orejas, pelo)
    head_area: np.ndarray
    eyes: np.ndarray  # (F, 4) franja de los ojos (lo que hay que salvar si la cara no cabe)
    eyes_area: np.ndarray
    body: np.ndarray  # (F, 4) cuerpo: de la barbilla hacia abajo, recortado a la foto
    body_area: np.ndarray
    center: tuple[float, float] | None  # centro de las caras (ponderado por área)
    grid: np.ndarray | None  # (n, n) saliencia normalizada a suma 1


def _side_air(boxes: np.ndarray, img_w: int, img_h: int, side: float, top: float, bottom: float) -> np.ndarray:
    """Aire por lado (izq., arriba, der., abajo) en fracción del lado mayor de la cara en
    píxeles, sin pedir más de lo que hay hasta el borde de la foto (lo que el original no
    tiene no se exige: una cara ya cortada en la foto no penaliza ningún recorte)."""
    px = np.maximum((boxes[:, 2] - boxes[:, 0]) * img_w, (boxes[:, 3] - boxes[:, 1]) * img_h)
    return np.stack(
        [
            np.minimum(side * px / img_w, boxes[:, 0]),
            np.minimum(top * px / img_h, boxes[:, 1]),
            np.minimum(side * px / img_w, 1 - boxes[:, 2]),
            np.minimum(bottom * px / img_h, 1 - boxes[:, 3]),
        ],
        axis=1,
    )


def _box_area(b: np.ndarray) -> np.ndarray:
    return np.clip(b[:, 2] - b[:, 0], 0.0, None) * np.clip(b[:, 3] - b[:, 1], 0.0, None)


def _saliency_grid(saliency: Mapping[str, Any] | None) -> np.ndarray | None:
    grid = saliency.get("grid") if saliency else None
    if grid is None:
        return None
    g = np.asarray(grid, dtype=float).ravel()
    n = math.isqrt(g.size)
    if n == 0:
        return None
    if n * n != g.size or not np.all(np.isfinite(g)):
        return None
    g = np.clip(g, 0.0, None).reshape(n, n)
    s = float(g.sum())
    return g / s if s > 0 else None


def prepare_photo(
    img_w: int,
    img_h: int,
    faces: Iterable[Sequence[float]] | None,
    saliency: Mapping[str, Any] | None,
    c: Mapping[str, Any],
) -> PhotoZones:
    if img_w <= 0 or img_h <= 0:
        raise ValueError(f"Tamaño de imagen no válido: {img_w}×{img_h}")
    sig = significant_faces(faces, c)
    boxes = np.array([_clip_face(f) for f in sig], dtype=float).reshape(-1, 4)
    raw = np.array([[float(v) for v in f[:4]] for f in sig], dtype=float).reshape(-1, 4)
    area = _box_area(boxes)
    m = c["face_air_min"]
    air_min = _side_air(boxes, img_w, img_h, m, m, m)
    air = np.maximum(_side_air(boxes, img_w, img_h, c["face_air"], c["face_air_top"], c["face_air_bottom"]), air_min)
    # Para dejar a alguien fuera hay que dejar fuera su cabeza, no solo la caja de YuNet
    # (de cejas a barbilla): si no, asoman una oreja o el pelo en el borde.
    head = np.stack(
        [boxes[:, 0] - air[:, 0], boxes[:, 1] - air[:, 1], boxes[:, 2] + air[:, 2], boxes[:, 3] + air_min[:, 3]], axis=1
    )
    # Los ojos, sobre la caja sin recortar (si la foto corta la frente, siguen en su sitio).
    eyes = np.clip(
        np.stack(
            [raw[:, 0], raw[:, 1] + _EYES[0] * raw[:, 3], raw[:, 0] + raw[:, 2], raw[:, 1] + _EYES[1] * raw[:, 3]],
            axis=1,
        ),
        0.0,
        1.0,
    )
    fw, fh = boxes[:, 2] - boxes[:, 0], boxes[:, 3] - boxes[:, 1]
    cx = (boxes[:, 0] + boxes[:, 2]) / 2
    half = c["body_width"] * fw / 2
    body = np.clip(np.stack([cx - half, boxes[:, 3], cx + half, boxes[:, 3] + c["body_height"] * fh], axis=1), 0.0, 1.0)
    center = None
    if len(boxes):
        cy = (boxes[:, 1] + boxes[:, 3]) / 2
        center = (float((cx * area).sum() / area.sum()), float((cy * area).sum() / area.sum()))
    return PhotoZones(
        w=int(img_w),
        h=int(img_h),
        faces=boxes,
        area=area,
        imp=np.sqrt(area / area.max()) if len(area) else area,
        air=air,
        air_min=air_min,
        head=head,
        head_area=_box_area(head),
        eyes=eyes,
        eyes_area=_box_area(eyes),
        body=body,
        body_area=_box_area(body),
        center=center,
        grid=_saliency_grid(saliency),
    )
