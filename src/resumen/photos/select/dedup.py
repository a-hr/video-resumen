"""Agrupado de duplicados y ráfagas (lógica pura, testeable)."""

from __future__ import annotations

import numpy as np


def group_duplicates(ts: list[float], emb: np.ndarray, phashes: list[str], cfg: dict) -> list[list[int]]:
    """Grupos (índices) de fotos casi iguales. Solo devuelve grupos de 2 o más.

    Dos fotos son duplicadas si:
      - están a menos de `time_window_s` y se parecen (coseno CLIP ≥ cos_near o pHash ≤ phash_near), o
      - se parecen muchísimo sin importar la hora (coseno ≥ cos_strict o pHash ≤ phash_strict).
    Los grupos son las componentes conexas (union-find), así una ráfaga larga queda junta.
    """
    n = len(ts)
    parent = list(range(n))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    if n:
        sims = emb @ emb.T
        bits = np.array([int(p, 16) for p in phashes], dtype=np.uint64)
        when = np.asarray(ts, dtype=float)
        ph = np.bitwise_count(bits[:, None] ^ bits[None, :])
        close = np.abs(when[:, None] - when[None, :]) <= cfg["time_window_s"]
        dup = (
            (close & ((sims >= cfg["cos_near"]) | (ph <= cfg["phash_near"])))
            | (sims >= cfg["cos_strict"])
            | (ph <= cfg["phash_strict"])
        )
        for i, j in zip(*np.nonzero(np.triu(dup, 1))):
            parent[find(int(i))] = find(int(j))

    groups: dict[int, list[int]] = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    return sorted((sorted(g) for g in groups.values() if len(g) > 1), key=lambda g: g[0])
