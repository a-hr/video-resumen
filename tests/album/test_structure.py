from datetime import datetime, timedelta, timezone

from resumen.album.story.naming import mode_name
from resumen.album.story.structure import (
    build_chapters,
    build_runs,
    build_scenes,
    fill_gps,
    split_scenes,
    trip_outliers,
)

TZ = timezone(timedelta(hours=1))
T0 = datetime(2025, 3, 12, 10, 0, tzinfo=TZ)
OPORTO = {"lat": 41.15, "lon": -8.61}
MATOSINHOS = {"lat": 41.18, "lon": -8.69}  # ~7 km: mismo destino
BRAGA = {"lat": 41.55, "lon": -8.42}  # ~47 km: otro destino
LISBOA = {"lat": 38.71, "lon": -9.14}  # ~275 km
CFG = {
    "chapter_merge_km": 15,
    "excursion_km": 60,
    "min_chapter_photos": 12,
    "scene_gap_minutes": 60,
    "scene_km": 0.5,
    "scene_move_minutes": 10,
    "min_scene_photos": 3,
    "day_start_hour": 4,
}


def it(minutes, gps=None, pinned=False):
    dt = T0 + timedelta(minutes=minutes)
    return {"ts": dt.timestamp(), "taken_at": dt.isoformat(), "gps": gps, "pinned": pinned}


def block(start_min, n, gps, step=5):
    return [it(start_min + k * step, gps) for k in range(n)]


def kinds(ch):
    return [(p["kind"], len(p["items"])) for p in ch["parts"]]


# --- GPS y atípicos --------------------------------------------------------


def test_fill_gps_from_nearest_in_time_within_limit():
    items = [it(0, OPORTO), it(30), it(600)]
    assert fill_gps(items, 120 * 60) == [OPORTO, OPORTO, None]


def test_small_far_away_block_in_time_is_outlier_unless_pinned():
    trip = block(0, 60, OPORTO)
    later = [it(60 * 24 * 20), it(60 * 24 * 20 + 5, pinned=True)]  # 20 días después
    assert trip_outliers(trip + later, 3, 0.05) == {60}


def test_two_big_blocks_are_both_kept():
    items = block(0, 30, OPORTO) + block(60 * 24 * 10, 30, LISBOA)
    assert trip_outliers(items, 3, 0.05) == set()


# --- capítulos -------------------------------------------------------------


def test_runs_split_when_leaving_destination():
    gps = [OPORTO, MATOSINHOS, OPORTO, LISBOA, LISBOA]
    assert build_runs(gps, 15) == [[0, 1, 2], [3, 4]]


def test_two_destinations_make_two_chapters():
    items = block(0, 20, OPORTO) + block(60 * 24, 20, LISBOA)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert [kinds(c) for c in chs] == [[("base", 20)], [("base", 20)]]


def test_short_trip_out_and_back_is_an_excursion():
    items = block(0, 20, OPORTO) + block(60 * 6, 5, BRAGA) + block(60 * 10, 20, OPORTO)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert [kinds(c) for c in chs] == [[("base", 20), ("excursion", 5), ("base", 20)]]


def test_big_detour_is_its_own_chapter_and_return_is_new_chapter():
    items = block(0, 20, OPORTO) + block(60 * 24, 20, BRAGA) + block(60 * 48, 20, OPORTO)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert len(chs) == 3


def test_stops_on_the_way_join_the_first_destination_as_transit():
    far1, far2 = {"lat": 40.97, "lon": -5.66}, {"lat": 40.66, "lon": -7.91}
    items = [it(0, far1)] + block(180, 2, far2) + block(60 * 40, 30, OPORTO)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert [kinds(c) for c in chs] == [[("transit", 3), ("base", 30)]]


def test_small_outing_near_the_base_at_the_end_is_an_excursion():
    items = block(0, 20, OPORTO) + block(60 * 24, 5, BRAGA)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert [kinds(c) for c in chs] == [[("base", 20), ("excursion", 5)]]


def test_gps_glitch_does_not_split_the_chapter():
    items = block(0, 15, OPORTO) + [it(80, LISBOA)] + block(85, 15, OPORTO)
    chs = build_chapters(items, [i["gps"] for i in items], CFG)
    assert len(chs) == 1 and len([i for p in chs[0]["parts"] for i in p["items"]]) == 31


# --- escenas ---------------------------------------------------------------


def namer_by_gps(items):
    def namer(idx):
        return mode_name([items[i]["name"] for i in idx])

    return namer


def named(items, names):
    for i, n in zip(items, names):
        i["name"] = n
    return items


def test_split_scenes_on_gap_day_and_move():
    near, far = OPORTO, {"lat": 41.16, "lon": -8.61}  # ~1,1 km
    items = [it(0, near), it(5, near), it(90, near), it(105, far), it(60 * 20, far)]
    idx = list(range(len(items)))
    assert split_scenes(idx, items, [i["gps"] for i in items], CFG) == [[0, 1], [2], [3], [4]]


def test_scenes_merge_same_name_and_absorb_tiny_ones():
    items = named(
        block(0, 4, OPORTO) + block(90, 4, OPORTO) + block(180, 1, OPORTO) + block(300, 5, OPORTO),
        ["Baixa"] * 8 + ["Bolhão"] + ["Ribeira"] * 5,
    )
    ch = {"parts": [{"kind": "base", "items": list(range(len(items)))}]}
    scenes = build_scenes(ch, items, [i["gps"] for i in items], CFG, namer_by_gps(items))
    assert [(s["name"], len(s["items"])) for s in scenes] == [("Baixa", 9), ("Ribeira", 5)]


def test_max_scenes_merges_closest_in_time():
    items = named(block(0, 4, OPORTO) + block(70, 4, OPORTO) + block(400, 4, OPORTO), ["A"] * 4 + ["B"] * 4 + ["C"] * 4)
    ch = {"parts": [{"kind": "base", "items": list(range(12))}]}
    scenes = build_scenes(ch, items, [i["gps"] for i in items], CFG, namer_by_gps(items), max_scenes=2)
    assert [len(s["items"]) for s in scenes] == [8, 4]


def test_excursion_part_is_a_single_scene():
    items = named(
        block(0, 4, OPORTO) + block(300, 3, BRAGA) + block(600, 4, OPORTO),
        ["Baixa"] * 4 + ["Braga"] * 3 + ["Baixa"] * 4,
    )
    ch = {
        "parts": [
            {"kind": "base", "items": [0, 1, 2, 3]},
            {"kind": "excursion", "items": [4, 5, 6]},
            {"kind": "base", "items": [7, 8, 9, 10]},
        ]
    }
    scenes = build_scenes(ch, items, [i["gps"] for i in items], CFG, namer_by_gps(items))
    assert [(s["kind"], s["name"]) for s in scenes] == [("base", "Baixa"), ("excursion", "Braga"), ("base", "Baixa")]


def test_mode_name_respects_min_share():
    assert mode_name(["a", "a", "b", None]) == "a"
    assert mode_name(["a", "b", "c", None], min_share=0.5) is None
