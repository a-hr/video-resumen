from datetime import datetime, timedelta, timezone

from resumen.photos.places import auto_title

T0 = datetime(2025, 3, 12, 18, 0, tzinfo=timezone(timedelta(hours=1)))


def photos(*places, days=1):
    return [
        {"place": {"city": c, "region": r, "country": "PT"}, "taken_at": (T0 + timedelta(days=k % days)).isoformat()}
        for k, (c, r) in enumerate(places)
    ]


def test_main_city_in_spanish_and_dates():
    assets = photos(*[("Lisbon", "Lisbon")] * 9, days=3)
    assert auto_title(assets, "carpeta", {"Lisbon": "Lisboa"}) == ("Lisboa", "12–14 de marzo de 2025")


def test_folder_name_wins_when_it_is_a_place_in_the_photos():
    assets = photos(*[("Villa Uno", "Comarca")] * 8, ("Villa Dos", "Comarca"))
    assert auto_title(assets, "Comarca", {})[0] == "Comarca"
    assert auto_title(assets, "Vacaciones 2025", {})[0] == "Villa Uno"


def test_region_when_no_city_dominates():
    assets = photos(*[(f"Villa {k}", "Comarca") for k in range(5)])
    assert auto_title(assets, "Vacaciones", {})[0] == "Comarca"
