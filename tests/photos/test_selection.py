from datetime import datetime, timedelta, timezone

from resumen.photos.select.selection import choose, fix_adjacent, mmr

TZ = timezone(timedelta(hours=2))
T0 = datetime(2025, 5, 10, 9, 0, tzinfo=TZ)
CFG = {
    "selection": {
        "moment_gap_minutes": 45,
        "moment_gps_km": 1.5,
        "moment_gps_min_gap_minutes": 10,
        "day_start_hour": 4,
        "allocation_power": 1.0,
        "mmr_lambda": 0.65,
        "adjacent_max_cos": 0.86,
        "redundant_cos": 0.88,
        "weak_score_ratio": 0.5,
        "near_dup_cos": 0.94,
        "opener_scenes": ["landscape", "sea", "sunset", "city"],
        "opener_faces": "avoid",
        "closer_scenes": ["group", "selfie", "sunset"],
        "opener_min_prob": 0.35,
        "closer_min_prob": 0.35,
        "closer_last_fraction": 0.33,
    }
}
NEUTRAL = {"landscape": 0.0, "sea": 0.0, "sunset": 0.0, "city": 0.0, "group": 0.0, "selfie": 0.0}


def photo(i, minutes, total=0.6, scene=None, pinned=False, faces=0):
    dt = T0 + timedelta(minutes=minutes)
    return {
        "id": f"P{i:02d}",
        "ts": dt.timestamp(),
        "taken_at": dt.isoformat(),
        "gps": None,
        "undated": False,
        "pinned": pinned,
        "total": total,
        "people": 0.0,
        "faces": faces,
        "scene": {**NEUTRAL, **(scene or {})},
    }


def make_sim(groups: dict[str, int], same=0.95, other=0.6):
    """Fotos del mismo «grupo visual» se parecen mucho; el resto, poco."""

    def sim(a, b):
        return 1.0 if a == b else same if groups.get(a, a) == groups.get(b, b) else other

    return sim


def div_from(sim, floor=0.7):
    return lambda a, b: max(0.0, (sim(a, b) - floor) / (1 - floor))


def test_mmr_prefers_variety_over_near_duplicates():
    rel = {"A": 0.9, "A2": 0.88, "B": 0.6}
    sim = make_sim({"A": 1, "A2": 1, "B": 2})
    assert mmr(["A", "A2", "B"], rel, div_from(sim), 2, 0.65, []) == ["A", "B"]


def test_fix_adjacent_swaps_within_moment():
    sim = make_sim({"a": 1, "b": 1, "c": 2})
    order = fix_adjacent(["a", "b", "c"], sim, 0.86, {"a": 0, "b": 0, "c": 0})
    assert order == ["a", "c", "b"]


def test_choose_returns_n_in_chronological_order_with_all_moments():
    # Tres momentos (huecos de 2 h), 6 fotos cada uno
    pool = [photo(m * 6 + k, m * 120 + k * 5, total=0.5 + 0.05 * k) for m in range(3) for k in range(6)]
    sim = make_sim({})  # todas distintas
    res = choose(pool, 9, CFG, sim, div_from(sim))
    assert len(res["order"]) == 9
    ts = {p["id"]: p["ts"] for p in pool}
    assert [ts[i] for i in res["order"]] == sorted(ts[i] for i in res["order"])
    body = [i for i in res["order"] if i not in (res["opener"], res["closer"])]
    assert {res["moment_of"][i] for i in body} == {0, 1, 2}


def test_choose_always_includes_pinned_even_if_weak():
    pool = [photo(k, k * 5, total=0.7) for k in range(10)]
    pool[3] = photo(3, 15, total=0.05, pinned=True)
    sim = make_sim({})
    res = choose(pool, 4, CFG, sim, div_from(sim))
    assert "P03" in res["order"] and len(res["order"]) == 4


def test_choose_skips_near_duplicates_and_weak_photos_rather_than_filling():
    # 4 fotos casi iguales y 1 floja: con N=4 se queda en 1 buena + ninguna floja
    pool = [photo(k, k, total=0.8) for k in range(4)] + [photo(9, 10, total=0.1)]
    sim = make_sim({f"P{k:02d}": 1 for k in range(4)})
    res = choose(pool, 4, CFG, sim, div_from(sim))
    assert "P09" not in res["order"]
    assert len(res["order"]) == 1


def test_choose_opens_with_landscape_and_closes_late_with_group():
    pool = [photo(k, k * 60, total=0.6) for k in range(8)]
    pool[4] = photo(4, 240, total=0.7, scene={"landscape": 0.8})
    pool[7] = photo(7, 420, total=0.6, scene={"group": 0.7}, faces=3)
    sim = make_sim({})
    res = choose(pool, 5, CFG, sim, div_from(sim))
    assert res["order"][0] == "P04" and res["opener"] == "P04"
    assert res["order"][-1] == "P07" and res["closer"] == "P07"


def test_birthday_template_opens_with_people_instead_of_landscape():
    pool = [photo(k, k * 60, total=0.6) for k in range(8)]
    pool[2] = photo(2, 120, total=0.7, scene={"landscape": 0.9})
    pool[5] = {**photo(5, 300, total=0.6, scene={"group": 0.8}, faces=4), "people": 0.9}
    sim = make_sim({})
    vac = choose(pool, 5, CFG, sim, div_from(sim))
    fel_cfg = {
        "selection": {
            **CFG["selection"],
            "opener_scenes": ["portrait", "group", "selfie"],
            "opener_faces": "prefer",
            "closer_scenes": ["group", "selfie"],
        }
    }
    fel = choose(pool, 5, fel_cfg, sim, div_from(sim))
    assert vac["opener"] == "P02" and fel["opener"] == "P05"
