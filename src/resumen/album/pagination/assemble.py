"""Del camino elegido al plan con huecos y recortes."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .candidates import Candidates
from .chapter import ChapterTable
from .context import ChapterContext
from .costs import asymmetry, color_cost
from .dynamic import BookPath
from .library import PreparedTemplate, norm_zone
from .model import ChapterPlan, PagePlan, Placement, SpreadPlan
from .settings import COMPONENTS, boundary_index


@dataclass
class _Body:
    """Lo que llena un pliego."""

    plans: list[PagePlan]
    rows: list[int]  # fotos colocadas
    detail: dict[str, float]  # desglose del coste de sus páginas
    template: str | None = None  # si es una maqueta de pliego


def build_plan(cx: ChapterContext, path: BookPath, first_page: int) -> ChapterPlan:
    ch, sp, c = cx.ch, cx.spreads, cx.ch.c
    boundary, last = boundary_index(c), len(path.spreads) - 1
    plan = ChapterPlan(spreads=[], skipped=[], reserves_used=[], cost=0.0)
    used: set[int] = set()
    seen: set[int] = set()  # escenas que ya han salido
    prev_cls, prev_sig, prev_last = boundary, -1, -1  # del pliego anterior; la última, su última foto
    for si, k in enumerate(path.spreads):
        left = first_page + 2 * si
        body = _spread_body(cx, k, {"left": left, "right": left + 1}, seen)
        cls, sig, first = int(sp.cls[k]), int(sp.sig[k]), int(sp.i[k])
        skipped = path.skips_before[si] + (path.skips_before[-1] if si == last else [])
        # partida solo si la última colocada del pliego anterior es de la misma escena (como en `best_path`)
        split = si > 0 and ch.scene[prev_last] == ch.scene[first]
        rhythm = c["w_rhythm"] if cls == prev_cls else 0.0
        _add(
            body.detail,
            {
                "skip": float(sum(ch.skip[j] for j in skipped)),
                "split": float(ch.split[first]) if split else 0.0,
                "rhythm": rhythm,
                "family": c["w_family"] * (float(cx.share[prev_sig, sig]) if prev_sig >= 0 else 0.0),
            },
        )
        if si == last and cls == boundary:
            _add(body.detail, {"rhythm": c["w_rhythm"]})
        prev_cls, prev_sig, prev_last = cls, sig, max(body.rows)
        used.update(body.rows)
        detail = {key: v for key, v in body.detail.items() if abs(v) > 1e-12}
        cost = float(sum(detail.values()))
        plan.cost += cost
        plan.spreads.append(SpreadPlan((left, left + 1), body.template, body.plans, cost, detail))
    plan.skipped = [ch.ids[p] for p in range(ch.n) if ch.must[p] and p not in used]
    plan.reserves_used = [ch.ids[p] for p in sorted(used) if not ch.must[p]]
    return plan


def _spread_body(cx: ChapterContext, k: int, pages: dict[str, int], seen: set[int]) -> _Body:
    """Las páginas del pliego candidato `k` (ver `SpreadCandidates.left`)."""
    left, right = int(cx.spreads.left[k]), int(cx.spreads.right[k])
    if left < -1:
        return _locked_body(cx, -2 - left, pages, seen)
    if left < 0:
        return _wide_body(cx, right, pages, seen)
    return _facing_body(cx, left, right, pages, seen)


def _locked_body(cx: ChapterContext, m: int, pages: dict[str, int], seen: set[int]) -> _Body:
    """Un pliego fijado: cada foto en el hueco que tenía. Su desglose es informativo."""
    ch = cx.ch
    lock, tpls = cx.locks[m]
    pos = {pid: k for k, pid in enumerate(ch.ids)}
    body = _Body([], [], {}, lock.templates[0] if len(lock.templates) == 1 else None)
    for tp, ids in zip(tpls, lock.pages):
        rows = np.array([pos[i] for i in ids], dtype=np.int64)
        order = np.argsort(rows)
        _add(body.detail, _page_detail(ch, tp, rows[order], np.array(tp.slot_type, dtype=np.int64)[order]))
        places = [_place_one(ch, tp, si, int(p), pages) for si, p in enumerate(rows)]
        body.plans += _page_plans(tp, pages, places, _starts(ch, rows[order], seen))
        body.rows += [int(p) for p in rows]
    return body


def _wide_body(cx: ChapterContext, ci: int, pages: dict[str, int], seen: set[int]) -> _Body:
    """Una maqueta que ocupa las dos páginas."""
    tp, rows, perm = _chosen(cx, cx.sp_cands, ci)
    places = _place(cx.ch, tp, rows, perm, pages)
    plans = _page_plans(tp, pages, places, _starts(cx.ch, rows, seen))
    return _Body(plans, [int(r) for r in rows], _page_detail(cx.ch, tp, rows, perm), tp.template.id)


def _facing_body(cx: ChapterContext, left: int, right: int, pages: dict[str, int], seen: set[int]) -> _Body:
    """Dos páginas enfrentadas, cada una con su maqueta."""
    body = _Body([], [], {})
    for side, ci in (("left", left), ("right", right)):
        tp, rows, perm = _chosen(cx, cx.side_cands[side], ci)
        _add(body.detail, _page_detail(cx.ch, tp, rows, perm))
        places = _place(cx.ch, tp, rows, perm, pages)
        body.plans += _page_plans(tp, pages, places, _starts(cx.ch, rows, seen))
        body.rows += [int(r) for r in rows]
    _add(body.detail, _facing_detail(cx, left, right))
    return body


def _facing_detail(cx: ChapterContext, left: int, right: int) -> dict[str, float]:
    """Lo que cuesta juntar esas dos páginas: lo mismo que suma `spread_candidates`."""
    ch, c = cx.ch, cx.ch.c
    L, R = cx.side_cands["left"], cx.side_cands["right"]
    (lt, lrows, _), (rt, rrows, _) = _chosen(cx, L, left), _chosen(cx, R, right)
    lb, rb = (any(sd.bleed for sd in tp.template.slots) for tp in (lt, rt))
    return {
        "skip": float(sum(ch.skip[j] for j in range(int(L.j[left]), int(R.i[right])))),
        "scene": c["w_scene_spread"] * float(ch.scene[lrows[-1]] != ch.scene[rrows[0]]),
        "color": float(color_cost(L.lab[left][None], R.lab[right][None], c)[0]),
        "balance": c["w_balance"] * max(0, abs(lt.k - rt.k) - c["balance_tolerance"]),
        "asymmetry": float(asymmetry(lt.k, rt.k, lt.template.id, rt.template.id, lb, rb, c)),
    }


def _chosen(cx: ChapterContext, cands: Candidates, ci: int) -> tuple[PreparedTemplate, np.ndarray, np.ndarray]:
    """(maqueta, fotos, tipo de hueco de cada una) de una candidata."""
    tp = cx.tpls[int(cands.tpl[ci])]
    return tp, cx.sels[tp.k].rows[int(cands.sel[ci])], tp.perms[int(cands.perm[ci])]


def _page_plans(
    tp: PreparedTemplate, pages: dict[str, int], places: list[Placement], starts: list[str]
) -> list[PagePlan]:
    """La página de una maqueta, o las dos si es de pliego (sus fotos, en la izquierda)."""
    res = tp.res
    if tp.side != "spread":
        return [PagePlan(pages[tp.side], tp.side, tp.template.id, places, starts, res.header, res.footer)]  # type: ignore[arg-type]
    head = res.header_side or "left"
    return [
        PagePlan(
            page=pages[side],
            side=side,  # type: ignore[arg-type]
            template=None,
            placements=places if side == "left" else [],
            scene_starts=starts if side == head else [],
            header=res.headers.get(side),
            footer=res.footers.get(side),
        )
        for side in ("left", "right")
    ]


def _add(detail: dict[str, float], more: dict[str, float]) -> None:
    for key, v in more.items():
        detail[key] = detail.get(key, 0.0) + v


def _page_detail(ch: ChapterTable, tp: PreparedTemplate, rows: np.ndarray, perm: np.ndarray) -> dict[str, float]:
    _, comps, _ = ch.table(tp)
    out = {k: float(comps[k][rows, perm].sum()) for k in COMPONENTS}
    sc = ch.scene[rows]
    change = sc[1:] != sc[:-1]
    labels = int(ch.start[rows[0]] and ch.label[rows[0]]) + int((change & ch.label[rows[1:]]).sum())
    out["scene"] = ch.c["w_scene_page"] * float(change.sum())
    out["label"] = ch.c["w_label"] * max(0, labels - (1 if tp.header else 0))
    return out


def _place(
    ch: ChapterTable, tp: PreparedTemplate, rows: np.ndarray, perm: np.ndarray, pages: dict[str, int]
) -> list[Placement]:
    """Huecos concretos: cada tipo, a sus fotos en orden cronológico y en orden de lectura."""
    out = []
    for ty in range(len(tp.type_sig)):
        mine = [int(r) for r, t in zip(rows, perm) if t == ty]
        out += [_place_one(ch, tp, si, p, pages) for p, si in zip(mine, tp.type_slots[ty])]
    out.sort(key=lambda pl: pl.slot)
    return out


def _place_one(ch: ChapterTable, tp: PreparedTemplate, si: int, p: int, pages: dict[str, int]) -> Placement:
    """La foto `p` en el hueco `si` de la maqueta."""
    slot = tp.res.slots[si]
    pid = ch.ids[p]
    if slot.fit == "contain":
        fr, crop = ch.contain(tp, si, p)
        rect = fr if tp.side == "spread" else ch.spec.to_spread(fr, tp.side)  # type: ignore[arg-type]
    else:
        safe = norm_zone(slot.face_box, (0.0, 0.0, 1.0, 1.0))
        crop = ch.crops.get(pid, slot.aspect, band=slot.band, safe=safe)
        rect = tp.spread_rects[si]
    dpi = ch.crops.dpi(pid, crop, rect[2], rect[3])
    return Placement(
        photo=pid,
        slot=si,
        rect=tuple(float(v) for v in rect),
        crop=crop,  # type: ignore[arg-type]
        dpi=float(dpi),
        size=slot.size,
        fit=slot.fit,
        bleed=slot.edges,
        pages=tuple(pages[s] for s in slot.sides),
    )


def _starts(ch: ChapterTable, rows: np.ndarray, seen: set[int]) -> list[str]:
    """Escenas cuya primera foto colocada está entre `rows` (y las marca como vistas)."""
    out = []
    for r in rows:
        s = int(ch.scene[r])
        if s not in seen:
            seen.add(s)
            out.append(ch.scene_names[s])
    return out
