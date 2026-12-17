"""Pliegos fijados a mano: ordenar y paginar lo que queda entre ellos."""

from __future__ import annotations

import math
from dataclasses import replace

from resumen.album.crop.cache import CropCache
from resumen.album.edits.document import HeldSpread
from resumen.album.edits.snapshot import median_ts
from resumen.album.geometry.spec import BookSpec
from resumen.album.pagination.model import ChapterPlan, Lock
from resumen.album.pagination.solve import paginate


def as_lock(held: HeldSpread) -> Lock:
    return Lock(tuple(held.templates), tuple(tuple(p) for p in held.pages))


def order_around_locks(photos: list, locks: list[HeldSpread], ts: dict[str, float]) -> list:
    """Las fotos del capítulo con las de cada pliego fijado seguidas, en su momento (`anchor`).

    El pliego fijado va antes de la primera foto suelta posterior a él, aunque lleve dentro
    alguna de otro rato: el usuario la puso ahí a propósito.
    """
    of = {i: m for m, lk in enumerate(locks) for i in lk.ids}
    blocks: dict[int, list] = {}
    for p in photos:
        if p.id in of:
            blocks.setdefault(of[p.id], []).append(p)
    keyed = [((p.ts, 1, p.id), [p]) for p in photos if p.id not in of]
    for m, block in blocks.items():
        at = locks[m].anchor
        at = at if at is not None else (median_ts(locks[m].ids, ts) or block[0].ts)
        keyed.append(((at, 0, block[0].id), block))
    return [p for _, block in sorted(keyed, key=lambda kb: kb[0]) for p in block]


def loose_runs(photos: list, locks: list[HeldSpread], ts: dict[str, float]) -> list[list]:
    """Tramos de fotos sueltas entre los pliegos fijados (uno más que pliegos; puede haber vacíos)."""
    of = {i: m for m, lk in enumerate(locks) for i in lk.ids}
    runs: list[list] = [[]]
    last = None
    for p in order_around_locks(photos, locks, ts):
        m = of.get(p.id)
        if m is None:
            runs[-1].append(p)
        elif m != last:
            runs.append([])
        last = m if m is not None else None
    return runs


def fit_locks(
    photos: list,
    locks: list[HeldSpread],
    ts: dict[str, float],
    pano_min: float,
    max_spreads: int | None,
    max_per_page: int,
) -> tuple[list[HeldSpread], int, int]:
    """Los pliegos fijados que se pueden mantener, y el mínimo y máximo de pliegos del capítulo.

    Una foto suelta entre dos conservados no llena un pliego sola: se suelta el vecino con
    menos fotos (antes uno normal que uno fijado a propósito) y se juntan. Con `max_spreads`
    (páginas puestas a mano) se sueltan además los que hagan falta para caber.
    """

    def alone(run: list) -> bool:
        return len(run) == 1 and run[0].aspect < pano_min

    def bounds(runs: list[list], n: int) -> tuple[int, int]:
        full = [r for r in runs if r and not alone(r)]
        return (
            n + sum(math.ceil(len(r) / (2 * max_per_page)) for r in full),
            n + sum(max(1, len(r) // 2) for r in full),
        )

    locks = list(locks)
    while True:
        # Los pliegos fijados en el orden del libro, para saber cuáles son vecinos de cada tramo
        first = {i: k for k, i in enumerate(p.id for p in order_around_locks(photos, locks, ts))}
        locks.sort(key=lambda lk: min(first[i] for i in lk.ids))
        runs = loose_runs(photos, locks, ts)
        low, high = bounds(runs, len(locks))
        bad = next((k for k, run in enumerate(runs) if alone(run)), None)
        if locks and bad is not None:
            near = [m for m in (bad - 1, bad) if 0 <= m < len(locks)]
        elif locks and max_spreads is not None and low > max_spreads:
            near = list(range(len(locks)))
        else:
            return locks, low, high
        locks.pop(min(near, key=lambda m: (locks[m].pinned, len(locks[m].ids), m)))


def paginate_body(
    photos: list,
    n_spreads: int,
    page: int,
    spec: BookSpec,
    crops: CropCache,
    pcfg: dict,
    locks: list[HeldSpread],
    ts: dict[str, float],
) -> tuple[ChapterPlan, list[HeldSpread], bool]:
    """`paginate` con los pliegos fijados, cediendo lo menos posible si no hay solución.

    Que estén todas las fotos del usuario importa más que conservar un pliego tal cual: antes
    de dejar fuera una fijada se sueltan los pliegos conservados. Devuelve
    (plan, pliegos que se mantienen, ¿hubo que dejar de exigir las fijadas?).
    """

    def run(photos: list, keep: list[HeldSpread]) -> ChapterPlan:
        fixed = [as_lock(lk) for lk in keep]
        return paginate(order_around_locks(photos, keep, ts), n_spreads, page, spec, crops, pcfg, fixed)

    tries = [locks]
    if locks:  # no debería hacer falta tras `fit_locks`: red de seguridad
        tries += [[lk for lk in locks if lk.pinned], []]
    error: ValueError | None = None
    for keep in tries:
        try:
            return run(photos, keep), keep, False
        except ValueError as e:
            error = error or e
    if not any(p.pinned for p in photos):
        assert error is not None
        raise error
    # Más fijadas de las que caben en sus pliegos: en vez de que falle el libro entero, se
    # paginan como elegidas de máximo valor y se avisa de las que no entran.
    loose = [replace(p, pinned=False, value=1.0) if p.pinned else p for p in photos]
    return run(loose, []), [], True
