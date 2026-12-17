"""Candidatas de pliego: pares de páginas y maquetas de pliego."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

import numpy as np

from .candidates import Candidates, best_indices
from .chapter import ChapterTable
from .costs import asymmetry, color_cost, density_class


@dataclass
class SpreadCandidates:
    """Candidatas de pliego: izquierda + derecha (o una maqueta de pliego)."""

    i: np.ndarray  # primera foto
    end: np.ndarray  # fotos consumidas al acabar
    cls: np.ndarray
    sig: np.ndarray  # firma de familias (para el ritmo)
    cost: np.ndarray
    left: np.ndarray  # candidata de página izquierda; −1, maqueta de pliego; −2 − m, el pliego fijado m
    right: np.ndarray  # candidata de página derecha, o de pliego-maqueta

    def take(self, idx: np.ndarray) -> SpreadCandidates:
        return SpreadCandidates(*(getattr(self, f.name)[idx] for f in fields(self)))

    def with_locked(self, i: int, end: int, cls: int, sig: int, lock: int) -> SpreadCandidates:
        """Con un pliego fijado como una candidata más, sin coste propio: no hay nada que decidir."""
        row = (i, end, cls, sig, 0.0, -2 - lock, 0)
        return SpreadCandidates(*(np.append(getattr(self, f.name), v) for f, v in zip(fields(self), row)))


def spread_candidates(
    ch: ChapterTable,
    left: Candidates,
    right: Candidates,
    wide: Candidates,
    nfam: int,
    tpl_code: np.ndarray,
    tpl_bleed: np.ndarray,
) -> SpreadCandidates:
    """Pares de páginas y maquetas de pliego (`wide`), podados a las mejores de cada tramo y clase.

    `nfam`: nº de familias; la firma de un pliego es familia izquierda × nfam + familia derecha.
    `tpl_code` y `tpl_bleed`: de cada maqueta, un nº por identificador y si va a sangre.
    """
    c = ch.c
    ends, starts = _groups(left.j), _groups(right.i)
    parts: list[tuple] = []
    for j, L in ends.items():
        skip = 0.0
        for gap in range(int(c["max_gap"]) + 1):
            j2 = j + gap
            if j2 >= ch.n:
                break
            if gap:
                skip += ch.skip[j2 - 1]
                if not math.isfinite(skip):
                    break
            if (R := starts.get(j2)) is None:
                continue
            new_scene = c["w_scene_spread"] if ch.scene[j - 1] != ch.scene[j2] else 0.0
            cost = _facing_cost(left, right, L, R, skip, new_scene, tpl_code, tpl_bleed, c)
            LL, RR = (x.ravel() for x in np.broadcast_arrays(L[:, None], R[None, :]))
            parts.append(
                (
                    left.i[LL],
                    right.j[RR],
                    density_class(left.k[LL] + right.k[RR], c),
                    left.fam[LL] * nfam + right.fam[RR],
                    cost.ravel(),
                    LL,
                    RR,
                )
            )
    if m := len(wide.i):
        both = wide.fam * nfam + wide.fam
        parts.append(
            (wide.i, wide.j, density_class(wide.k, c), both, wide.cost, np.full(m, -1, dtype=np.int64), np.arange(m))
        )
    if not parts:
        z = np.zeros(0, dtype=np.int64)
        return SpreadCandidates(z, z, z, z, np.zeros(0), z, z)
    s = SpreadCandidates(*(np.concatenate(col) for col in zip(*parts)))
    return s.take(best_indices([s.i, s.end, s.cls], s.sig, s.cost, int(c["spread_options"])))


def _facing_cost(
    left: Candidates,
    right: Candidates,
    L: np.ndarray,
    R: np.ndarray,
    skip: float,
    new_scene: float,
    tpl_code: np.ndarray,
    tpl_bleed: np.ndarray,
    c: Mapping[str, Any],
) -> np.ndarray:
    """(L, R): coste de enfrentar cada página izquierda con cada derecha."""
    lt, rt = left.tpl[L][:, None], right.tpl[R][None, :]
    lk, rk = left.k[L][:, None], right.k[R][None, :]
    return (
        left.cost[L][:, None]
        + right.cost[R][None, :]
        + skip
        + new_scene
        + color_cost(left.lab[L][:, None, :], right.lab[R][None, :, :], c)
        + c["w_balance"] * np.clip(np.abs(lk - rk) - c["balance_tolerance"], 0, None)
        + asymmetry(lk, rk, tpl_code[lt], tpl_code[rt], tpl_bleed[lt], tpl_bleed[rt], c)
    )


def _groups(keys: np.ndarray) -> dict[int, np.ndarray]:
    """Índices de cada valor de `keys`, en orden."""
    order = np.argsort(keys, kind="stable")
    values, first = np.unique(keys[order], return_index=True)
    return {int(v): grp for v, grp in zip(values, np.split(order, first[1:]))}
