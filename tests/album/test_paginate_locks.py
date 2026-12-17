"""Pliegos conservados y «otra maqueta»."""

from dataclasses import replace

import pytest
from support.chapters import CFG, FACE, LANDSCAPE, PORTRAIT, SPEC, make, placed_ids

from resumen.album.pagination.library import lock_problem
from resumen.album.pagination.model import Lock
from resumen.album.pagination.solve import alternatives, paginate


def _lock_from(plan, k):
    sp = plan.spreads[k]
    if sp.template:
        return Lock((sp.template,), (tuple(pl.photo for pl in sp.page_plans[0].placements),))
    return Lock(
        tuple(pp.template for pp in sp.page_plans),
        tuple(tuple(pl.photo for pl in pp.placements) for pp in sp.page_plans),
    )


def test_locked_spreads_are_reproduced_exactly():
    photos, crops = make(
        [("1.1", 6, PORTRAIT, FACE, True), ("1.2", 5, LANDSCAPE, [], True), ("1.3", 4, PORTRAIT, [], True)]
    )
    plan = paginate(photos, 3, 2, SPEC, crops, CFG)
    again = paginate(photos, 3, 2, SPEC, crops, CFG, [_lock_from(plan, k) for k in range(3)])
    for a, b in zip(plan.spreads, again.spreads):
        assert a.page_plans == b.page_plans and a.template == b.template
    assert not again.skipped


def test_the_rest_is_laid_out_around_a_locked_spread():
    photos, crops = make([("1.1", 12, PORTRAIT, [], True)])
    lock = Lock(("p1-portrait", "p2-portraits"), (("IMG_006",), ("IMG_004", "IMG_005")))  # huecos al gusto
    plan = paginate(photos, 4, 2, SPEC, crops, CFG, [lock])
    k = next(k for k, sp in enumerate(plan.spreads) if "IMG_006" in [pl.photo for pl in sp.page_plans[0].placements])
    assert [[pl.photo for pl in pp.placements] for pp in plan.spreads[k].page_plans] == [
        ["IMG_006"],
        ["IMG_004", "IMG_005"],
    ]
    ids = placed_ids(plan)
    assert sorted(ids) == [p.id for p in photos] and len(plan.spreads) == 4
    assert abs(plan.cost - sum(sp.cost for sp in plan.spreads)) < 1e-6


def test_bad_locks_are_rejected():
    photos, crops = make([("1.1", 6, PORTRAIT, [], True)])
    assert lock_problem(Lock(("p1-portrait", "no-existe"), (("a",), ("b",))), SPEC, CFG)
    assert lock_problem(Lock(("p1-portrait", "p1-portrait"), (("a", "b"), ("c",))), SPEC, CFG)
    assert lock_problem(Lock(("p1-portrait", "p1-portrait"), (("a",), ("a",))), SPEC, CFG)
    assert lock_problem(Lock(("p1-portrait", "p1-portrait"), (("a",), ("b",))), SPEC, CFG) is None
    with pytest.raises(ValueError, match="seguidas"):
        paginate(photos, 2, 2, SPEC, crops, CFG, [Lock(("p1-portrait", "p1-portrait"), (("IMG_000",), ("IMG_003",)))])


def test_alternatives_are_varied_sorted_and_complete():
    photos, crops = make(
        [("1.1", 2, PORTRAIT, FACE, True), ("1.1", 2, LANDSCAPE, [], True), ("1.2", 1, PORTRAIT, [], True)]
    )
    alts = alternatives(photos, 2, SPEC, crops, CFG, limit=10)
    assert len(alts) >= 5
    costs = [a.cost for a in alts]
    assert costs[0] == min(costs)
    seen = [tuple(pp.template for pp in a.page_plans) + (a.template,) for a in alts]
    assert len(seen) == len(set(seen))
    for a in alts:
        assert sorted(pl.photo for pp in a.page_plans for pl in pp.placements) == [p.id for p in photos]
    best = paginate([replace(p, pinned=True) for p in photos], 1, 2, SPEC, crops, CFG).spreads[0]
    assert seen[0] == tuple(pp.template for pp in best.page_plans) + (best.template,)


def test_alternatives_of_too_many_photos_are_empty():
    photos, crops = make([("1.1", 13, PORTRAIT, [], True)])
    assert alternatives(photos, 2, SPEC, crops, CFG) == []
