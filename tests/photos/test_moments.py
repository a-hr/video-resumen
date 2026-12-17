from datetime import datetime, timedelta, timezone

import pytest

from resumen.photos.select.moments import allocate, build_moments

CFG = {"moment_gap_minutes": 45, "moment_gps_km": 1.5, "moment_gps_min_gap_minutes": 10, "day_start_hour": 4}
TZ = timezone(timedelta(hours=2))
T0 = datetime(2025, 5, 10, 9, 0, tzinfo=TZ)


def item(minutes, gps=None):
    dt = T0 + timedelta(minutes=minutes)
    return {"ts": dt.timestamp(), "taken_at": dt.isoformat(), "gps": gps}


# --- momentos -------------------------------------------------------------


def test_split_on_time_gap():
    items = [item(0), item(10), item(20), item(90), item(95)]
    assert build_moments(items, CFG) == [[0, 1, 2], [3, 4]]


def at(*times):
    return [{"ts": t.timestamp(), "taken_at": t.isoformat(), "gps": None} for t in times]


def test_day_starts_at_4am():
    # 03:50 y 04:20 son días distintos aunque solo haya 30 min entre ellas
    assert build_moments(at(datetime(2025, 5, 11, 3, 50, tzinfo=TZ), datetime(2025, 5, 11, 4, 20, tzinfo=TZ)), CFG) == [
        [0],
        [1],
    ]
    # 23:50 y 00:20 siguen siendo la misma noche
    assert build_moments(
        at(datetime(2025, 5, 10, 23, 50, tzinfo=TZ), datetime(2025, 5, 11, 0, 20, tzinfo=TZ)), CFG
    ) == [[0, 1]]


def test_split_on_gps_jump_with_some_time_gap():
    a, b = {"lat": 43.32, "lon": 11.33}, {"lat": 43.42, "lon": 11.33}  # ~11 km
    items = [item(0, a), item(5, a), item(20, b)]
    assert build_moments(items, CFG) == [[0, 1], [2]]
    # Mismo salto pero solo 2 minutos después: no corta (foto desde un barco, etc.)
    items = [item(0, a), item(2, b)]
    assert build_moments(items, CFG) == [[0, 1]]


def test_merge_smallest_gaps_when_too_many_moments():
    items = [item(0), item(60), item(300), item(360), item(1000)]
    assert len(build_moments(items, CFG)) == 5
    merged = build_moments(items, CFG, max_moments=3)
    assert merged == [[0, 1], [2, 3], [4]]


# --- reparto (cálculo de cupos) ------------------------------------------


@pytest.mark.parametrize("counts,n", [([10, 5, 1], 8), ([3, 3, 3], 9), ([20, 1, 1, 1], 6), ([1, 1, 1], 2)])
def test_allocation_sums_to_n_and_respects_caps(counts, n):
    q = allocate(counts, n)
    assert sum(q) == min(n, sum(counts))
    assert all(0 <= qi <= c for qi, c in zip(q, counts))


def test_allocation_minimum_one_per_moment():
    q = allocate([30, 1, 1, 1], 10)
    assert q[1:] == [1, 1, 1] and q[0] == 7


def test_allocation_is_proportional():
    assert allocate([10, 5, 5], 8) == [4, 2, 2]


def test_allocation_with_fewer_photos_than_requested():
    assert allocate([2, 1], 10) == [2, 1]


def test_allocation_honours_floors_for_pinned_photos():
    q = allocate([10, 10, 2], 6, floors=[0, 0, 2])
    assert q[2] == 2 and sum(q) == 6


def test_allocation_power_flattens_big_moments():
    strict = allocate([40, 4, 4], 12)
    soft = allocate([40, 4, 4], 12, power=0.5)
    assert soft[0] < strict[0] and sum(soft) == 12


def test_allocation_is_deterministic():
    assert allocate([7, 7, 7], 10) == allocate([7, 7, 7], 10)
