"""Puntos de entrada: paginar un capítulo y otras maquetas para un pliego."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import numpy as np

from resumen.album.crop.cache import CropCache
from resumen.album.geometry.spec import BookSpec

from .assemble import build_plan
from .context import build_context
from .dynamic import BookPath, best_path
from .model import ChapterPlan, Infeasible, Lock, PhotoIn, SpreadPlan
from .settings import config


def alternatives(
    photos: list[PhotoIn],
    first_page: int,
    spec: BookSpec,
    crops: CropCache,
    cfg: Mapping[str, Any] | None,
    limit: int = 12,
    per_template: int = 2,
) -> list[SpreadPlan]:
    """Las mejores composiciones de **un** pliego con exactamente esas fotos, de menor a mayor coste.

    Variadas: ninguna maqueta de página sale más de `per_template` veces en el mismo lado.
    Lista vacía si no caben (o es una sola foto que no da para un pliego).
    """
    c = {**config(cfg), "page_options": 64, "spread_options": 64, "max_drops": 0}
    photos = [replace(p, must=True, pinned=True) for p in photos]
    n = len(photos)
    if not 1 <= n <= 2 * int(c["max_photos_page"]):
        return []
    cx = build_context(photos, spec, crops, c)
    sp = cx.spreads
    full = np.flatnonzero((sp.i == 0) & (sp.end == n)) if len(sp.i) else np.zeros(0, dtype=np.int64)
    out: list[SpreadPlan] = []
    used: dict[tuple[str, str], int] = {}
    fallback = None
    for k in full[np.lexsort((full, sp.cost[full]))]:
        left, right = int(sp.left[k]), int(sp.right[k])
        if left < 0:
            names = [("spread", cx.tpls[int(cx.sp_cands.tpl[right])].template.id)]
        else:
            names = [
                (s, cx.tpls[int(cx.side_cands[s].tpl[x])].template.id) for s, x in (("left", left), ("right", right))
            ]
        if any(used.get(nm, 0) >= per_template for nm in names):
            continue
        if sp.cost[k] >= c["w_forbidden"]:  # un recorte absurdo: solo si no hay nada mejor
            fallback = int(k) if fallback is None else fallback
            continue
        for nm in names:
            used[nm] = used.get(nm, 0) + 1
        out.append(build_plan(cx, BookPath([int(k)], [[], []], 0.0), first_page).spreads[0])
        if len(out) >= limit:
            break
    if not out and fallback is not None:
        out.append(build_plan(cx, BookPath([fallback], [[], []], 0.0), first_page).spreads[0])
    return out


def paginate(
    photos: list[PhotoIn],
    n_spreads: int,
    first_page: int,
    spec: BookSpec,
    crops: CropCache,
    cfg: Mapping[str, Any] | None,
    locks: list[Lock] | None = None,
) -> ChapterPlan:
    """Pagina el cuerpo de un capítulo en `n_spreads` pliegos desde la página izquierda `first_page`.

    `photos` en orden cronológico (las escenas, seguidas). `locks`: pliegos fijados; sus fotos
    tienen que venir **seguidas** en `photos` (el orden del bloque da igual) y el resto se
    pagina alrededor. Ver el docstring del módulo.
    """
    c = config(cfg)
    locks = list(locks or [])
    locked = {i for lk in locks for i in lk.ids}
    if n_spreads < 1:
        raise ValueError(f"Hace falta al menos un pliego (se pidieron {n_spreads})")
    if first_page % 2:
        raise ValueError(f"El cuerpo empieza en una página izquierda (par), no en la {first_page}")
    n = len(photos)
    if n - len(locked) < n_spreads - len(locks):
        raise ValueError(f"Hay {n} fotos para {n_spreads} pliegos: hace falta al menos una por pliego (una panorámica)")
    if len({p.id for p in photos}) != n:
        raise ValueError("Hay fotos repetidas en el capítulo")
    photos = [replace(p, must=True, pinned=True) if p.id in locked else p for p in photos]
    try:
        return _paginate(photos, n_spreads, first_page, spec, crops, c, locks)
    except Infeasible as e:
        error = e
    # Plan B. Una elegida solo se salta entre páginas (como mucho `max_gap` dentro de un pliego)
    # y dentro de una página solo se saltan reservas: con más elegidas de las que caben y fijadas
    # lejos unas de otras (p. ej. 20 elegidas en un pliego, fijadas la primera y la última) no hay
    # camino aunque el capítulo sí quepa. Entonces se quitan de antemano las no fijadas más flojas
    # (reservas primero), las mínimas que hagan falta (búsqueda binaria), y se cobran como saltos.
    # Quitándolas todas solo quedan las fijadas, contiguas: si eso no cabe, es que es imposible.
    order = sorted(
        (k for k, p in enumerate(photos) if not p.pinned), key=lambda k: (photos[k].must, photos[k].value, k)
    )
    room = min(len(order), n - len(locked) - (n_spreads - len(locks)))

    def attempt(r: int) -> ChapterPlan | None:
        drop = set(order[:r])
        try:
            return _paginate(
                [p for k, p in enumerate(photos) if k not in drop], n_spreads, first_page, spec, crops, c, locks
            )
        except Infeasible:
            return None

    best = attempt(room) if room > 0 else None
    if best is None:
        raise error
    lo, hi = 0, room  # attempt(lo) imposible, attempt(hi) posible
    while hi - lo > 1:
        mid = (lo + hi) // 2
        got = attempt(mid)
        if got is None:
            lo = mid
        else:
            hi, best = mid, got
    return _charge_dropped(best, photos, set(order[:hi]), c)


def _charge_dropped(plan: ChapterPlan, photos: list[PhotoIn], dropped: set[int], c: Mapping[str, Any]) -> ChapterPlan:
    """Cobra como saltos las fotos quitadas de antemano (plan B), en el pliego donde caen."""
    idx = {p.id: k for k, p in enumerate(photos)}
    lasts = [max(idx[pl.photo] for pp in sp.page_plans for pl in pp.placements) for sp in plan.spreads]
    for k in sorted(dropped):
        p = photos[k]
        if not p.must:
            continue
        cost = float(c["w_skip"]) * (0.5 + min(1.0, max(0.0, p.value)))
        sp = plan.spreads[next((t for t, last in enumerate(lasts) if last >= k), len(lasts) - 1)]
        sp.cost_detail["skip"] = sp.cost_detail.get("skip", 0.0) + cost
        sp.cost += cost
        plan.cost += cost
    placed = {pl.photo for sp in plan.spreads for pp in sp.page_plans for pl in pp.placements}
    plan.skipped = [p.id for p in photos if (p.must or p.pinned) and p.id not in placed]
    return plan


def _paginate(
    photos: list[PhotoIn],
    n_spreads: int,
    first_page: int,
    spec: BookSpec,
    crops: CropCache,
    c: Mapping[str, Any],
    locks: list[Lock] | None = None,
) -> ChapterPlan:
    """El cálculo de `paginate` (ya validada la entrada); `Infeasible` si no hay camino."""
    cx = build_context(photos, spec, crops, c, locks)
    return build_plan(cx, best_path(cx.ch, cx.spreads, n_spreads, cx.share, c), first_page)
