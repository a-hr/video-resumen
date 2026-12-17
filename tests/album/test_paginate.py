"""Paginación por programación dinámica: casos sintéticos (tamaños, caras y escenas a medida)
y los capítulos reales de .cache (si están)."""

from dataclasses import replace

import numpy as np
import pytest
from support.chapters import CFG, FACE, LANDSCAPE, PORTRAIT, SPEC, make, page_photos, placed_ids

from resumen.album.pagination import solve
from resumen.album.pagination.assemble import build_plan
from resumen.album.pagination.candidates import best_indices
from resumen.album.pagination.costs import prominence_cost, split_cost
from resumen.album.pagination.dynamic import best_path
from resumen.album.pagination.settings import CLASSES, config
from resumen.album.pagination.solve import paginate

# --- estructura ------------------------------------------------------------------------


def test_exact_spreads_pages_and_sides():
    photos, crops = make(
        [("1.1", 5, PORTRAIT, [], True), ("1.2", 4, PORTRAIT, FACE, True), ("1.3", 5, PORTRAIT, [], True)]
    )
    plan = paginate(photos, 3, 10, SPEC, crops, CFG)
    assert [sp.pages for sp in plan.spreads] == [(10, 11), (12, 13), (14, 15)]
    W, H, b = SPEC.width, SPEC.height, SPEC.bleed
    for sp in plan.spreads:
        assert [(pp.page, pp.side) for pp in sp.page_plans] == [(sp.pages[0], "left"), (sp.pages[1], "right")]
        for pp in sp.page_plans:
            assert sp.template or pp.placements, "toda página lleva al menos una foto"
            assert len(pp.placements) <= CFG["max_photos_page"]
            for pl in pp.placements:
                x, y, w, h = pl.rect
                assert -b - 1e-6 <= x and x + w <= 2 * W + b + 1e-6 and -b - 1e-6 <= y and y + h <= H + b + 1e-6
                assert set(pl.pages) <= set(sp.pages)
                if not sp.template:  # una maqueta de página no se sale de su página (salvo el sangrado)
                    lo = 0.0 if pp.side == "left" else W
                    assert lo - b - 1e-6 <= x and x + w <= lo + W + b + 1e-6
                    assert pl.pages == (pp.page,)
        assert abs(sp.cost - sum(sp.cost_detail.values())) < 1e-6
    assert abs(plan.cost - sum(sp.cost for sp in plan.spreads)) < 1e-6


def test_no_photo_twice_and_chronological_between_pages():
    photos, crops = make(
        [
            ("1.1", 7, PORTRAIT, [], True),
            ("1.2", 3, LANDSCAPE, [], False),
            ("1.3", 6, PORTRAIT, FACE, True),
            ("1.4", 4, PORTRAIT, [], False),
        ]
    )
    plan = paginate(photos, 3, 2, SPEC, crops, CFG)
    ids = placed_ids(plan)
    assert len(ids) == len(set(ids))
    order = {p.id: i for i, p in enumerate(photos)}
    pages = [sorted(order[i] for i in pg) for pg in page_photos(plan) if pg]
    for a, b in zip(pages, pages[1:]):
        assert a[-1] < b[0], "una foto de una página nunca es posterior a una de la siguiente"
    must = {p.id for p in photos if p.must}
    assert set(plan.skipped) == must - set(ids)
    assert set(plan.reserves_used) == {i for i in ids if i not in must}


def test_pinned_photos_are_always_placed():
    photos, crops = make([("1.1", 6, PORTRAIT, [], True), ("1.2", 10, PORTRAIT, [], False)])
    # reservas flojas y fijadas: sin fijar, ninguna entraría (sobran fotos para 2 pliegos)
    photos = [replace(p, pinned=True, value=0.05) if i in (8, 13) else p for i, p in enumerate(photos)]
    plan = paginate(photos, 1, 4, SPEC, crops, CFG)
    ids = set(placed_ids(plan))
    assert {"IMG_008", "IMG_013"} <= ids
    assert {p.id for p in photos if p.must} <= ids


def _with_values(photos, values, reserve_value=0.2):
    """Las elegidas con los valores dados (en orden) y las reservas con `reserve_value`."""
    it = iter(values)
    return [replace(p, value=next(it)) if p.must else replace(p, value=reserve_value) for p in photos]


@pytest.mark.parametrize("lead", [1, 2])
def test_leading_reserves_of_a_scene_can_be_skipped_at_the_cut(lead):
    """Saltarse las reservas del principio de una escena en el corte entre pliegos no la parte:
    añadir reservas (que se pueden saltar gratis) nunca empeora el óptimo ni obliga a usarlas."""
    base, crops0 = make([("A", 4, PORTRAIT, [], True), ("B", 4, PORTRAIT, [], True)])
    values = [p.value for p in base]
    plain = paginate(base, 2, 2, SPEC, crops0, CFG)
    photos, crops = make([("A", 4, PORTRAIT, [], True), ("B", lead, PORTRAIT, [], False), ("B", 4, PORTRAIT, [], True)])
    plan = paginate(_with_values(photos, values), 2, 2, SPEC, crops, CFG)
    assert plan.cost <= plain.cost + 1e-9
    assert not plan.reserves_used
    assert all("split" not in sp.cost_detail for sp in plan.spreads)


def test_far_apart_pinned_photos_in_an_overflowing_chapter():
    """20 elegidas en un pliego con la primera y la última fijadas: no se pueden saltar más de
    `max_gap` entre las dos páginas, pero el capítulo cabe (se quitan las más flojas)."""
    photos, crops = make([("1.1", 20, PORTRAIT, [], True)])
    photos = [replace(p, pinned=True) if i in (0, 19) else p for i, p in enumerate(photos)]
    plan = paginate(photos, 1, 2, SPEC, crops, CFG)
    ids = placed_ids(plan)
    assert {"IMG_000", "IMG_019"} <= set(ids)
    assert sorted(plan.skipped) == sorted(p.id for p in photos if p.id not in ids)
    sp = plan.spreads[0]
    want = sum(CFG["w_skip"] * (0.5 + p.value) for p in photos if p.id in plan.skipped)
    assert sp.cost_detail["skip"] == pytest.approx(want)
    assert abs(sp.cost - sum(sp.cost_detail.values())) < 1e-6 and abs(plan.cost - sp.cost) < 1e-6
    v = {p.id: p.value for p in photos}  # se quitan antes las flojas
    free = [v[i] for i in ids if i not in ("IMG_000", "IMG_019")]
    assert sum(free) / len(free) > sum(v[i] for i in plan.skipped) / len(plan.skipped)


def _reference_dp(ch, sp, B, c):
    """Programación dinámica de referencia, en Python y con la última foto colocada en el estado
    (sin el truco de «sigue la escena»): (pliegos, consumidas, clase, fin del último pliego)."""
    c0 = CLASSES.index(c["boundary_class"])
    V = {(0, 0, c0, 0): 0.0}
    by_start: dict[int, list[int]] = {}
    for k in range(len(sp.i)):
        by_start.setdefault(int(sp.i[k]), []).append(k)
    for s in range(B + 1):
        for i in range(ch.n + 1):
            for (_, _, cl, e), v in sorted((key, v) for key, v in V.items() if key[:2] == (s, i)):
                if i < ch.n and np.isfinite(ch.skip[i]):
                    key = (s, i + 1, cl, e)
                    V[key] = min(V.get(key, np.inf), v + float(ch.skip[i]))
                for k in by_start.get(i, []) if s < B else []:
                    cls, end = int(sp.cls[k]), int(sp.end[k])
                    split = float(ch.split[i]) if s > 0 and ch.scene[e - 1] == ch.scene[i] else 0.0
                    t = v + float(sp.cost[k]) + split + (c["w_rhythm"] if cls == cl > 0 else 0.0)
                    V[(s + 1, end, cls, end)] = min(V.get((s + 1, end, cls, end), np.inf), t)
    return min(v + (c["w_rhythm"] if cl == c0 > 0 else 0.0) for (s, i, cl, _), v in V.items() if (s, i) == (B, ch.n))


def test_dp_matches_a_plain_reference(monkeypatch):
    """La DP vectorizada da el mismo óptimo que la de referencia sobre las mismas candidatas
    (sin repetición de familia, que es lo único aproximado)."""
    seen = {}
    real = best_path

    def spy(ch, sp, B, share, c):
        path = real(ch, sp, B, share, c)
        seen["got"], seen["ref"] = path.total, _reference_dp(ch, sp, B, c)
        return path

    monkeypatch.setattr(solve, "best_path", spy)
    photos, crops = make(
        [
            ("1.1", 3, PORTRAIT, FACE, True),
            ("1.2", 2, PORTRAIT, [], False),
            ("1.2", 5, PORTRAIT, [], True),
            ("1.3", 3, LANDSCAPE, [], False),
            ("1.3", 4, PORTRAIT, FACE, True),
            ("1.4", 1, PORTRAIT, [], False),
            ("1.4", 7, PORTRAIT, [], True),
        ]
    )
    for B in (3, 4, 5):
        paginate(photos, B, 2, SPEC, crops, {**CFG, "w_family": 0.0})
        assert seen["got"] == pytest.approx(seen["ref"], abs=1e-9), B


def test_page_and_spread_scene_starts_match_placements():
    photos, crops = make(
        [
            ("1.1", 4, PORTRAIT, [], True),
            ("1.2", 5, PORTRAIT, [], True),
            ("1.3", 3, PORTRAIT, [], True),
            ("1.4", 4, PORTRAIT, [], True),
        ]
    )
    plan = paginate(photos, 4, 6, SPEC, crops, CFG)
    scene = {p.id: p.scene for p in photos}
    starts = [s for sp in plan.spreads for pp in sp.page_plans for s in pp.scene_starts]
    assert starts == ["1.1", "1.2", "1.3", "1.4"]
    seen: set[str] = set()
    for sp in plan.spreads:
        for pp in sp.page_plans:
            new = [
                scene[pl.photo]
                for pl in sorted(pp.placements, key=lambda q: photos.index(next(p for p in photos if p.id == q.photo)))
            ]
            fresh = list(dict.fromkeys(s for s in new if s not in seen))
            if not sp.template:
                assert pp.scene_starts == fresh
            seen |= set(new)


# --- calidad ---------------------------------------------------------------------------


def test_deterministic():
    spec = [("1.1", 6, PORTRAIT, FACE, True), ("1.2", 3, LANDSCAPE, [], False), ("1.3", 7, PORTRAIT, [], True)]
    a = paginate(*_args(spec, 3))
    b = paginate(*_args(spec, 3))
    assert repr(a) == repr(b)


def _args(spec_list, n):
    photos, crops = make(spec_list)
    return photos, n, 2, SPEC, crops, CFG


def test_reported_cost_is_the_optimum(monkeypatch):
    """El coste del plan (suma del desglose) es el mínimo que encontró la programación dinámica."""
    seen = {}
    real = build_plan

    def spy(ch, path, *args):
        seen["total"] = path.total
        return real(ch, path, *args)

    monkeypatch.setattr(solve, "build_plan", spy)
    photos, crops = make(
        [("1.1", 5, PORTRAIT, FACE, True), ("1.2", 4, LANDSCAPE, [], False), ("1.3", 6, PORTRAIT, [], True)]
    )
    plan = paginate(photos, 3, 2, SPEC, crops, CFG)
    assert abs(plan.cost - seen["total"]) < 1e-6


def test_impossible_requests_raise_in_spanish():
    photos, crops = make([("1.1", 2, PORTRAIT, [], True)])
    with pytest.raises(ValueError, match="al menos una por pliego"):
        paginate(photos, 3, 2, SPEC, crops, CFG)
    with pytest.raises(ValueError, match="izquierda"):
        paginate(photos, 1, 3, SPEC, crops, CFG)
    many, crops = make([("1.1", 13, PORTRAIT, [], True)])
    many = [replace(p, pinned=True) for p in many]
    with pytest.raises(ValueError, match="No hay forma"):
        paginate(many, 1, 2, SPEC, crops, CFG)


def test_single_photo_chapter_uses_a_spread_template():
    photos, crops = make([("1.1", 1, PORTRAIT, FACE, True)])
    plan = paginate(photos, 1, 2, SPEC, crops, CFG)
    assert plan.spreads[0].template is not None and placed_ids(plan) == ["IMG_000"]


def test_prominence_cost_rewards_strong_photos_big_and_ignores_tiny_weak_ones():
    c = config({})
    big, small, tiny = 1.0, c["prominence_floor"], 0.0
    # la buena gana más que la floja por ir grande: la mejor se lleva el hueco mayor
    gain_strong = prominence_cost(0.9, small, c) - prominence_cost(0.9, big, c)
    gain_weak = prominence_cost(0.2, small, c) - prominence_cost(0.2, big, c)
    assert gain_strong > 0 > gain_weak
    # por debajo del suelo, una floja no gana nada por encoger más
    assert prominence_cost(0.0, tiny, c) == prominence_cost(0.0, small, c) == 0.0


def test_top_matches_brute_force():
    rng = np.random.default_rng(3)
    n = 400
    g1, g2, sub = rng.integers(0, 4, n), rng.integers(5, 9, n), rng.integers(0, 6, n)
    cost = rng.integers(0, 20, n).astype(float)  # con empates, para el desempate por índice
    got = best_indices([g1, g2], sub, cost, 2)
    best: dict = {}
    for i in range(n):  # la mejor de cada (grupo, sub), a igual coste el índice menor
        key = (g1[i], g2[i], sub[i])
        if key not in best or cost[i] < cost[best[key]]:
            best[key] = i
    by_group: dict = {}
    for (a, b, _), i in best.items():
        by_group.setdefault((a, b), []).append(i)
    want = sorted(i for idx in by_group.values() for i in sorted(idx, key=lambda i: (cost[i], i))[:2])
    assert got.tolist() == want


def test_split_cost_ramp_and_orphans():
    c = config({})
    fit = c["scene_fit"]
    assert split_cost(fit, 3, c) == c["w_split"]
    assert c["w_split_big"] < split_cost(fit + 2, 3, c) < c["w_split"]
    assert split_cost(2 * fit + 4, 6, c) == pytest.approx(c["w_split_big"])
    assert split_cost(fit, 1, c) == pytest.approx(c["w_split"] + c["w_orphan"])
