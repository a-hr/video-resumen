import pytest

from resumen.album.story.curate import (
    Curator,
    chapter_photo_target,
    chapter_spreads,
    mmr_variety,
    page_budget,
    pick_hero,
    shot_type,
    spreads_in,
)

PCFG = {
    "auto": True,
    "per_sqrt_candidate": 2.4,
    "min": 24,
    "max": 80,
    "default": 40,
    "photos_per_page": 2.2,
    "front_spreads": 1,
    "min_chapter_spreads": 2,
    "chapter_power": 0.7,
    "scene_power": 0.6,
    "reserve_ratio": 0.5,
}
CCFG = {
    "mmr_lambda": 0.6,
    "variety_bonus": 0.08,
    "hero_scenes": ["landscape", "sea", "sunset", "city"],
    "hero_min_prob": 0.3,
    "hero_min_megapixels": 10,
    "hero_weights": {"scene": 0.6, "people": 0.5, "resolution": 0.5},
    "people_min_score": 0.6,
    "people_min_prob": 0.5,
    "detail_min_prob": 0.4,
}


def test_shot_types():
    assert shot_type({"group": 0.7}, 0, 0.0, CCFG) == "people"
    assert shot_type({}, 2, 0.7, CCFG) == "people"
    assert shot_type({}, 1, 0.55, CCFG) == "wide"  # cara diminuta al fondo: no es «de gente»
    assert shot_type({"food": 0.5}, 0, 0.0, CCFG) == "detail"
    assert shot_type({"landscape": 0.8}, 0, 0.0, CCFG) == "wide"


@pytest.mark.parametrize("n,expected", [(10, 24), (600, 60), (5000, 80)])
def test_page_budget_scales_with_sqrt_and_is_even(n, expected):
    assert page_budget(n, PCFG) == expected
    assert page_budget(n, PCFG) % 2 == 0


def test_spreads_leave_first_and_last_page_single():
    assert spreads_in(24) == 11


def test_chapter_spreads_proportional_with_floors_and_caps():
    s = chapter_spreads([300, 40, 12], 30, PCFG)
    assert sum(s) == 30 and s[0] > s[1] >= 2 and s[2] >= 2
    # capítulo diminuto: no más pliegos de los que llenaría
    s = chapter_spreads([200, 3], 40, PCFG)
    assert s[1] <= 2 and sum(s) == 40
    # pocos pliegos para tantos capítulos: mínimo 1 cada uno
    assert chapter_spreads([50, 50, 50], 4, PCFG) == [2, 1, 1]


def test_chapter_photo_target():
    assert chapter_photo_target(1, 50, 2.2) == 1  # solo la apertura
    assert chapter_photo_target(4, 50, 2.2) == 1 + 13
    assert chapter_photo_target(4, 5, 2.2) == 5


def item(i, total, scene=None, mp=12, people=0.0):
    return {"id": i, "total": total, "scene": scene or {}, "megapixels": mp, "people": people}


def test_hero_prefers_wide_high_resolution_without_people():
    items = [
        item("selfie", 0.9, {"selfie": 0.9}, people=0.9),
        item("small", 0.8, {"sea": 0.9}, mp=3),
        item("view", 0.75, {"landscape": 0.9}, mp=12),
    ]
    assert pick_hero(items, CCFG) == "view"
    assert pick_hero(items, CCFG, exclude={"view"}) == "small"


def make_sim(groups, same=0.95, other=0.6):
    def sim(a, b):
        return 1.0 if a == b else same if groups[a] == groups[b] else other

    return sim


def div_from(sim, floor=0.7):
    return lambda a, b: max(0.0, (sim(a, b) - floor) / (1 - floor))


def test_variety_bonus_brings_a_different_kind_of_shot():
    rel = {"w1": 0.80, "w2": 0.79, "p1": 0.74}
    shots = {"w1": "wide", "w2": "wide", "p1": "people"}
    sim = make_sim({"w1": 1, "w2": 2, "p1": 3})
    assert mmr_variety(list(rel), rel, div_from(sim), shots, 2, 0.6, 0.0, []) == ["w1", "w2"]
    assert mmr_variety(list(rel), rel, div_from(sim), shots, 2, 0.6, 0.08, []) == ["w1", "p1"]


def curator(score, groups, weak=0.3, already=()):
    sim = make_sim(groups)
    return Curator(
        score=score,
        shots=dict.fromkeys(score, "wide"),
        sim=sim,
        div=div_from(sim),
        weak=weak,
        redundant=0.88,
        near_dup=0.94,
        cfg=CCFG,
        pages_cfg=PCFG,
        already=list(already),
    )


def test_curator_respects_quotas_pins_and_near_duplicates():
    scenes = [["a1", "a2", "a3", "a4"], ["b1", "b2"], ["c1"]]
    score = {"a1": 0.9, "a2": 0.89, "a3": 0.6, "a4": 0.5, "b1": 0.7, "b2": 0.65, "c1": 0.4}
    cur = curator(score, {"a1": 1, "a2": 1, "a3": 2, "a4": 3, "b1": 4, "b2": 5, "c1": 6})  # a1≈a2
    picks = cur.chapter(scenes, {"b2"}, 5)
    flat = [i for p in picks for i in p.chosen]
    assert len(flat) == 5 and sorted(cur.already) == sorted(flat)
    assert "b2" in flat and "c1" in flat  # fijada y mínimo una por escena
    assert not ({"a1", "a2"} <= set(flat))  # casi idénticas: nunca las dos
    assert all(r not in flat for p in picks for r in p.reserves)


def test_curator_with_fewer_distinct_photos_than_target():
    (pick,) = curator({"a1": 0.9, "a2": 0.89}, {"a1": 1, "a2": 1}).chapter([["a1", "a2"]], set(), 2)
    assert pick.chosen == ["a1"] and pick.reserves == []


def test_the_hero_counts_and_keeps_its_lookalikes_out():
    cur = curator({"h": 0.9, "a1": 0.89, "a2": 0.5}, {"h": 1, "a1": 1, "a2": 2})
    (pick,) = cur.chapter([["a1", "a2"]], set(), 2, hero="h")
    assert pick.chosen == ["a2"] and cur.already == ["h", "a2"]


def test_by_hand_takes_exactly_what_the_user_chose():
    (pick,) = curator({"a": 0.2, "b": 0.9, "c": 0.5}, {"a": 1, "b": 1, "c": 1}).by_hand([["a", "b", "c"]], {"a", "b"})
    assert pick.chosen == ["b", "a"] and pick.reserves == []
