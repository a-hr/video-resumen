"""Programación dinámica sobre las candidatas."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np

from .chapter import ChapterTable
from .model import Infeasible
from .settings import CLASSES, INF, boundary_index
from .spreads import SpreadCandidates


@dataclass
class BookPath:
    spreads: list[int]  # candidatas de pliego del camino, en orden
    skips_before: list[list[int]]  # fotos saltadas antes de cada pliego (y al final, en la última)
    total: float


NC = len(CLASSES)
NS = 2 * NC  # estados: clase del pliego anterior × 2 + «sigue la escena»
START, SKIP, SPREAD = range(3)  # cómo se ha llegado a un estado


def best_path(ch: ChapterTable, sp: SpreadCandidates, B: int, share: np.ndarray, c: Mapping[str, Any]) -> BookPath:
    """Programación dinámica sobre (fotos consumidas, pliegos hechos, clase del anterior, «sigue
    la escena»).

    «Sigue la escena» (g) dice si la última foto colocada es de la misma escena que la siguiente
    por consumir: solo entonces un pliego que empieza ahí parte una escena. Sin ello, saltarse
    las reservas del principio de una escena en el corte entre pliegos pagaba una escena partida
    (con viuda) que no existe, y la paginación metía esas reservas a la fuerza.
    """
    search = _Search(ch, sp, B, share, c)
    for s in range(B + 1):
        search.skip_photos(s)
        if s < B and len(sp.i):
            search.add_spread(s)
    return search.path()


class _Search:
    """La tabla de la programación dinámica: [pliegos hechos, fotos consumidas, estado]."""

    def __init__(self, ch: ChapterTable, sp: SpreadCandidates, B: int, share: np.ndarray, c: Mapping[str, Any]):
        self.ch, self.sp, self.B = ch, sp, B
        n = ch.n
        shape = (B + 1, n + 1, NS)
        self.cost = np.full(shape, INF)
        self.kind = np.full(shape, START, dtype=np.int8)
        self.cand = np.full(shape, -1, dtype=np.int64)  # pliego con el que se llega
        self.prev = np.zeros(shape, dtype=np.int64)  # estado del que se viene
        self.sig = np.full(shape, -1, dtype=np.int64)  # firma de familias del último pliego
        # Lo que rodea al cuerpo (apertura, cierre) cuenta como un pliego más para el ritmo
        boundary = boundary_index(c)
        self.cost[0, 0, 2 * boundary] = 0.0
        cls = np.arange(NS) // 2
        self.goes_on = (np.arange(NS) % 2).astype(float)
        self.rhythm = np.where((cls[:, None] == np.arange(NC)[None, :]) & (cls[:, None] > 0), c["w_rhythm"], 0.0)
        self.end_cost = np.where((cls == boundary) & (cls > 0), c["w_rhythm"], 0.0)
        # same[i]: las fotos i e i + 1 son de la misma escena (la última no tiene siguiente)
        self.same = np.zeros(n + 1, dtype=bool)
        self.same[: n - 1] = ch.scene[1:] == ch.scene[:-1]
        self.goes_on_at = np.zeros(n + 1, dtype=np.int64)  # «sigue la escena» al acabar un pliego ahí
        self.goes_on_at[1:n] = self.same[: n - 1]
        # una fila más, de ceros, para «sin pliego anterior» (firma −1)
        self.family = float(c["w_family"]) * np.vstack([share, np.zeros(share.shape[1])])

    def skip_photos(self, s: int) -> None:
        """Saltos con `s` pliegos hechos, en orden; «sigue la escena» se conserva si la escena sigue."""
        every, classes = np.arange(NS), np.arange(NC)
        for i in range(self.ch.n):
            if not math.isfinite(self.ch.skip[i]):
                continue
            cost = self.cost[s, i] + self.ch.skip[i]
            src = dst = every
            if not self.same[i]:  # cambia la escena: de los dos estados de cada clase, el más barato
                pair = cost.reshape(NC, 2)
                pick = np.argmin(pair, axis=1)
                src, cost, dst = 2 * classes + pick, pair[classes, pick], 2 * classes
            better = cost < self.cost[s, i + 1, dst] - 1e-12
            at = (s, i + 1, dst[better])
            self.cost[at], self.kind[at], self.prev[at] = cost[better], SKIP, src[better]
            self.sig[at] = self.sig[s, i, src[better]]

    def add_spread(self, s: int) -> None:
        """Un pliego más: todas las candidatas a la vez, para cada estado anterior."""
        sp, ncand = self.sp, np.arange(len(self.sp.i))
        split = self.ch.split[sp.i] if s > 0 else np.zeros(len(sp.i))  # antes del primero está la apertura
        total = (
            self.cost[s][sp.i]
            + sp.cost[:, None]
            + split[:, None] * self.goes_on[None, :]
            + self.rhythm[:, sp.cls].T
            + self.family[self.sig[s][sp.i], sp.sig[:, None]]
        )
        # El destino de una candidata no depende del estado del que viene: primero el mejor estado
        # anterior de cada una (a igual coste, el menor), luego la mejor por destino. Así se ordenan
        # 8 veces menos filas que con candidatas × estados, con los mismos desempates.
        prev = np.argmin(total, axis=1)
        cost = total[ncand, prev]
        target = sp.end * NS + 2 * sp.cls + self.goes_on_at[sp.end]
        order = np.lexsort((ncand, prev, cost, target))
        order = order[np.isfinite(cost[order])]
        if not len(order):
            return
        first = np.ones(len(order), dtype=bool)
        first[1:] = target[order][1:] != target[order][:-1]
        best = order[first]
        end, state = target[best] // NS, target[best] % NS
        better = cost[best] < self.cost[s + 1, end, state] - 1e-12
        k, at = best[better], (s + 1, end[better], state[better])
        self.cost[at], self.kind[at], self.cand[at] = cost[k], SPREAD, k
        self.prev[at], self.sig[at] = prev[k], sp.sig[k]

    def path(self) -> BookPath:
        """El camino más barato que consume todas las fotos en `B` pliegos, reconstruido hacia atrás."""
        final = self.cost[self.B, self.ch.n] + self.end_cost
        st = int(np.argmin(final))
        if not math.isfinite(final[st]):
            raise Infeasible(
                "No hay forma de llenar los pliegos del capítulo con sus fotos "
                "(demasiadas fijadas o demasiado pocas fotos)"
            )
        total = float(final[st])
        chosen: list[int] = []
        skips: list[list[int]] = [[]]  # los de detrás de cada pliego ya visto; al final, los del principio
        s, i = self.B, self.ch.n
        while s > 0 or i > 0:
            kind, k, prev = self.kind[s, i, st], int(self.cand[s, i, st]), int(self.prev[s, i, st])
            if kind == SKIP:
                i -= 1
                skips[-1].append(i)
            elif kind == SPREAD:
                chosen.append(k)
                skips.append([])
                s, i = s - 1, int(self.sp.i[k])
            else:
                break
            st = prev
        return BookPath(spreads=chosen[::-1], skips_before=[sorted(x) for x in reversed(skips)], total=total)
