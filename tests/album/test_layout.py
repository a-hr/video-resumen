from resumen.album.layout.balance import ChapterLoad, balance_spreads
from resumen.album.layout.inputs import photo_values
from resumen.album.texts.content import roman


def test_balance_keeps_spreads_when_everyone_can_fill_them():
    loads = [ChapterLoad(must=10, reserves=4, spreads=2), ChapterLoad(must=30, reserves=10, spreads=5)]
    assert balance_spreads(loads, 6) == ([2, 5], 0)


def test_balance_moves_spreads_from_thin_to_tight_chapters():
    # el primero solo puede llenar 2 pliegos (5 fotos → 2 páginas por pliego): cede 2
    loads = [
        ChapterLoad(must=4, reserves=1, spreads=4),
        ChapterLoad(must=40, reserves=5, spreads=3),
        ChapterLoad(must=12, reserves=4, spreads=3),
    ]
    spreads, removed = balance_spreads(loads, 6)
    assert spreads == [2, 5, 3] and removed == 0


def test_balance_removes_spreads_nobody_can_fill():
    loads = [ChapterLoad(must=3, reserves=0, spreads=4), ChapterLoad(must=2, reserves=0, spreads=2)]
    spreads, removed = balance_spreads(loads, 6)
    assert spreads == [1, 1] and removed == 4
    assert balance_spreads([ChapterLoad(must=1, reserves=0, spreads=2, panorama=True)], 6) == ([1], 1)
    assert balance_spreads([ChapterLoad(must=1, reserves=0, spreads=2)], 6) == ([0], 2)  # vertical: sin cuerpo


def test_photo_values_mix_score_and_scene_rank():
    v = photo_values({"a": 0.9, "b": 0.5, "c": 0.7}, [["c", "a"], ["b"]], 0.6)
    assert v["a"] == 0.8 and v["b"] == 0.4 and v["c"] == 0.7
    assert photo_values({}, [], 0.6) == {}


def test_roman():
    assert [roman(n) for n in (1, 4, 9, 14, 40)] == ["I", "IV", "IX", "XIV", "XL"]


def test_balance_single_photo_gets_a_spread_only_if_panoramic():
    loads = [ChapterLoad(must=1, reserves=0, spreads=1), ChapterLoad(must=20, reserves=4, spreads=3)]
    assert balance_spreads(loads, 6) == ([0, 4], 0)
    loads = [ChapterLoad(must=1, reserves=0, spreads=1, panorama=True), ChapterLoad(must=20, reserves=4, spreads=3)]
    assert balance_spreads(loads, 6) == ([1, 3], 0)
