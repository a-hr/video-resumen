"""Candidatas de página: qué fotos y con qué maqueta."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np

from .chapter import ChapterTable
from .library import PreparedTemplate
from .settings import EPS


@dataclass
class PhotoSelection:
    """Selecciones de k fotos: ventanas contiguas [i, j) con reservas interiores saltadas."""

    rows: np.ndarray  # (N, k) índices de foto, crecientes
    i: np.ndarray  # (N,) inicio de la ventana (primera colocada)
    j: np.ndarray  # (N,) fin (última colocada + 1)
    bounds: np.ndarray  # (N,) cambios de escena dentro
    labels: np.ndarray  # (N,) escenas con rótulo que empiezan aquí


def selections(ch: ChapterTable, k: int, max_drops: int) -> PhotoSelection:
    n = ch.n
    droppable = ch.reserve & ~ch.pinned
    rows: list[tuple[int, ...]] = []
    for i in range(n):
        for L in range(k, k + max_drops + 1):
            j = i + L
            if j > n or (k < L and k < 2):
                break
            if k == L:
                rows.append(tuple(range(i, j)))
                continue
            inner = [p for p in range(i + 1, j - 1) if droppable[p]]
            for drop in itertools.combinations(inner, L - k):
                rows.append(tuple(p for p in range(i, j) if p not in drop))
    R = np.array(rows, dtype=np.int64).reshape(-1, k)
    if not len(R):
        z = np.zeros(0, dtype=np.int64)
        return PhotoSelection(R, z, z, z, z)
    sc = ch.scene[R]
    change = sc[:, 1:] != sc[:, :-1]
    labels = (ch.start[R[:, 0]] & ch.label[R[:, 0]]).astype(np.int64) + (change & ch.label[R[:, 1:]]).sum(1)
    return PhotoSelection(rows=R, i=R[:, 0].copy(), j=R[:, -1] + 1, bounds=change.sum(1), labels=labels)


@dataclass
class Candidates:
    """Candidatas (de página o de pliego-maqueta) en arrays paralelos."""

    i: np.ndarray
    j: np.ndarray
    k: np.ndarray
    cost: np.ndarray
    lab: np.ndarray  # (N, 3) color medio ponderado por área (NaN si no hay)
    fam: np.ndarray
    tpl: np.ndarray  # índice en la lista de maquetas
    sel: np.ndarray  # índice de la selección (de su k)
    perm: np.ndarray  # índice de la permutación de tipos

    @staticmethod
    def concat(parts: list[Candidates]) -> Candidates:
        if not parts:
            z = np.zeros(0, dtype=np.int64)
            return Candidates(z, z, z, np.zeros(0), np.zeros((0, 3)), z, z, z, z)
        return Candidates(
            *(
                np.concatenate([getattr(p, f) for p in parts])
                for f in ("i", "j", "k", "cost", "lab", "fam", "tpl", "sel", "perm")
            )
        )

    def take(self, idx: np.ndarray) -> Candidates:
        return Candidates(*(getattr(self, f)[idx] for f in ("i", "j", "k", "cost", "lab", "fam", "tpl", "sel", "perm")))


def evaluate_pages(ch: ChapterTable, tp: PreparedTemplate, tpl_index: int, fam: int, sel: PhotoSelection) -> Candidates:
    """Mejor asignación foto→hueco de cada selección en una maqueta (exacta) + términos de página."""
    C, _, A = ch.table(tp)
    R = sel.rows
    N, k = R.shape
    G = C[R]  # (N, k, tipos)
    ar = np.arange(k)
    costs = G[:, ar[None, :], tp.perms].sum(-1)  # (N, P)
    best = np.argmin(costs, axis=1)
    assign = costs[np.arange(N), best]
    c = ch.c
    missing = np.maximum(0, sel.labels - (1 if tp.header else 0))
    total = assign + c["w_scene_page"] * sel.bounds + c["w_label"] * missing
    # Color medio de la página, ponderado por el área de cada foto
    w = A[R][np.arange(N)[:, None], ar[None, :], tp.perms[best]] * ch.has_lab[R]
    labs = np.nan_to_num(ch.lab[R])
    sw = w.sum(1)
    lab = np.where(sw[:, None] > 0, (w[:, :, None] * labs).sum(1) / np.maximum(sw, EPS)[:, None], np.nan)
    z = np.full(N, tpl_index, dtype=np.int64)
    return Candidates(
        i=sel.i,
        j=sel.j,
        k=np.full(N, k, dtype=np.int64),
        cost=total,
        lab=lab,
        fam=np.full(N, fam, dtype=np.int64),
        tpl=z,
        sel=np.arange(N, dtype=np.int64),
        perm=best,
    )


def best_indices(groups: list[np.ndarray], sub: np.ndarray, cost: np.ndarray, keep: int) -> np.ndarray:
    """Índices de las `keep` mejores por grupo, con `sub` distinto (la mejor de cada sub primero).

    `groups`: claves enteras del grupo (de mayor a menor importancia). Determinista: a igual
    coste, el índice menor.
    """
    if not len(cost):
        return np.zeros(0, dtype=np.int64)
    # Las claves se empaquetan en un solo entero (base mixta según el rango de cada columna):
    # mismo orden lexicográfico, pero ordenar 1 clave en vez de 4 es ~5 veces más rápido con
    # los cientos de miles de pliegos candidatos de un capítulo grande.
    group = _pack(groups)
    sub = np.asarray(sub, dtype=np.int64)
    smin = int(sub.min())
    key = group * (int(sub.max()) - smin + 1) + (sub - smin)
    # 1) la mejor de cada (grupo, sub); lexsort es estable: a igual coste, el índice menor
    order = np.lexsort((cost, key))
    k = key[order]
    first = np.ones(len(order), dtype=bool)
    first[1:] = k[1:] != k[:-1]
    cand = order[first]
    # 2) por grupo, las `keep` más baratas
    order = cand[np.lexsort((cand, cost[cand], group[cand]))]
    g = group[order]
    new = np.ones(len(order), dtype=bool)
    new[1:] = g[1:] != g[:-1]
    start = np.maximum.accumulate(np.where(new, np.arange(len(order)), 0))
    rank = np.arange(len(order)) - start
    return np.sort(order[rank < keep])


def _pack(cols: list[np.ndarray]) -> np.ndarray:
    """Empaqueta columnas enteras en una clave int64 que conserva su orden lexicográfico."""
    key = np.zeros(len(cols[0]), dtype=np.int64)
    for col in cols:
        col = np.asarray(col, dtype=np.int64)
        lo = int(col.min())
        span = int(col.max()) - lo + 1
        if int(key.max(initial=0)) >= (2**62) // span:  # no pasa con capítulos reales
            raise OverflowError("claves de agrupación demasiado grandes")
        key = key * span + (col - lo)
    return key
