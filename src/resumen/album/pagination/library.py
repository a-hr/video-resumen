"""Maquetas preparadas para calcular y pliegos fijados."""

from __future__ import annotations

import itertools
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np

from resumen.album import templates as T
from resumen.album.geometry.spec import BookSpec, Rect

from .model import Lock
from .settings import config


def norm_zone(zone, full: tuple[float, ...] | None = None) -> tuple[float, ...] | None:
    """Franja o zona segura redondeada a 3 decimales (como la clave de CropCache); None si es todo."""
    if zone is None:
        return None
    if full is not None and all(abs(float(a) - b) < 1e-6 for a, b in zip(zone, full)):
        return None
    return tuple(round(float(v), 3) for v in zone)


@dataclass(frozen=True, eq=False)
class PreparedTemplate:
    """Una maqueta resuelta para un lado, con sus huecos agrupados en tipos idénticos."""

    template: T.Template
    side: str  # left | right | spread
    res: T.Resolved
    k: int
    header: bool
    family: str
    slot_type: tuple[int, ...]  # tipo de cada hueco
    type_sig: tuple[tuple, ...]  # firma de cada tipo (clave de recorte, medidas…)
    type_slots: tuple[tuple[int, ...], ...]  # huecos de cada tipo, en orden de lectura
    perms: np.ndarray  # (P, k): tipo asignado a cada foto (permutaciones distintas)
    spread_rects: tuple[Rect, ...]  # rect de cada hueco en coordenadas de pliego


@lru_cache(maxsize=512)
def _prepare_tpl(t: T.Template, spec: BookSpec, side: str) -> PreparedTemplate:
    res = T.resolve(t, spec, side)  # type: ignore[arg-type]
    sigs: list[tuple] = []
    slot_type: list[int] = []
    rects: list[Rect] = []
    for i, s in enumerate(res.slots):
        r = s.rect if side == "spread" else spec.to_spread(s.rect, side)  # type: ignore[arg-type]
        rects.append(r)
        if s.fit == "cover":
            sig = (
                "cover",
                round(s.aspect, 3),
                norm_zone(s.band),
                norm_zone(s.face_box, (0.0, 0.0, 1.0, 1.0)),
                round(s.rect[2], 2),
                round(s.rect[3], 2),
                round(s.area, 4),
                s.size,
            )
        else:
            sig = ("contain", i)
        if sig not in sigs:
            sigs.append(sig)
        slot_type.append(sigs.index(sig))
    order = sorted(range(len(rects)), key=lambda i: (round(rects[i][1], 1), round(rects[i][0], 1)))
    type_slots = tuple(tuple(i for i in order if slot_type[i] == ty) for ty in range(len(sigs)))
    perms = np.array(sorted(set(itertools.permutations(slot_type))), dtype=np.int64).reshape(-1, len(slot_type))
    return PreparedTemplate(
        template=t,
        side=side,
        res=res,
        k=len(res.slots),
        header=res.header is not None,
        family=t.family or t.id,
        slot_type=tuple(slot_type),
        type_sig=tuple(sigs),
        type_slots=type_slots,
        perms=perms,
        spread_rects=tuple(rects),
    )


def template_library(spec: BookSpec, c: Mapping[str, Any]) -> tuple[list[PreparedTemplate], list[PreparedTemplate]]:
    """Maquetas de página (para ambos lados) y de pliego que la paginación puede usar."""
    kmax = int(c["max_photos_page"])
    pages = [
        _prepare_tpl(t, spec, side) for t in T.body_templates() if 1 <= t.count <= kmax for side in ("left", "right")
    ]
    spreads = [_prepare_tpl(t, spec, "spread") for t in T.spread_templates()]
    return pages, spreads


@lru_cache(maxsize=8)
def share_matrix(nfam: int) -> np.ndarray:
    """Familias en común entre dos firmas de pliego (izq. × nfam + der.), sin contar dos veces."""
    sig = np.arange(nfam * nfam)
    a1, a2 = sig // nfam, sig % nfam
    in1 = (a1[:, None] == a1[None, :]) | (a1[:, None] == a2[None, :])
    in2 = ((a2[:, None] == a1[None, :]) | (a2[:, None] == a2[None, :])) & (a2 != a1)[:, None]
    return in1.astype(float) + in2.astype(float)


# --- API -------------------------------------------------------------------------------


def lock_problem(lock: Lock, spec: BookSpec, cfg: Mapping[str, Any] | None = None) -> str | None:
    """Por qué un pliego fijado no vale (maqueta desconocida o con otro nº de huecos), o None."""
    got = locked_templates(lock, template_library(spec, config(cfg)))
    if got is None:
        return "la maqueta ya no existe"
    if len(lock.ids) != len(set(lock.ids)):
        return "repite fotos"
    return None if all(tp.k == len(p) for tp, p in zip(got, lock.pages)) else "no cuadra con sus fotos"


def locked_templates(
    lock: Lock, library: tuple[list[PreparedTemplate], list[PreparedTemplate]]
) -> list[PreparedTemplate] | None:
    sides = ("spread",) if len(lock.templates) == 1 else ("left", "right")
    if len(lock.templates) != len(lock.pages):
        return None
    by_key = {(tp.template.id, tp.side): tp for tp in library[0] + library[1]}
    got = [by_key.get((t, side)) for t, side in zip(lock.templates, sides)]
    return got if all(got) else None  # type: ignore[return-value]
