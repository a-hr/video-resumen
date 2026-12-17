"""Fotogramas de Live Photos: reparto del hueco y propuesta de instantes (puro)."""

import pytest

from resumen.album.live import clamp_time, split_rect, strip_times, suggested
from resumen.album.models import PhotoElement

TRIM = (0.0, 0.0, 300.0, 300.0)


def test_split_keeps_the_slot_and_the_gutter():
    a, b, c, d = split_rect((20, 30, 105, 145), 5, TRIM)
    assert (a, d) == ((20, 30, 50, 70), (75, 105, 50, 70)) and b[:2] == (75, 30) and c[:2] == (20, 105)


def test_split_with_bleed_is_even_after_the_cut():
    a, b, c, d = split_rect((-3, -3, 306, 306), 5, TRIM)
    assert a[2] - 3 == b[2] - 3 == pytest.approx(147.5) and a[3] == c[3]
    left, right, *_ = split_rect((100, -3, 203, 306), 5, TRIM)  # a sangre solo por un lado
    assert left[2] == right[2] - 3


def test_strip_takes_the_sharpest_of_each_stretch():
    live = {"sharpness": [1, 9, 1, 5, 6, 2, 0, 0, 7, 3], "fps": 10}
    assert strip_times(live, 1.1, 5) == [0.1, 0.3, 0.4, 0.6, 0.8]
    assert strip_times(live, 0.35, 5) == [0.0, 0.1, 0.2]  # clip muy corto: todos
    assert strip_times({}, 2.0, 5) == []


def test_suggested_are_four_different_in_order():
    strip = [0.1, 0.4, 0.6, 0.9, 1.2, 1.5, 1.8, 2.1]
    assert suggested({"sequence": [0.8, 1.3, 1.8, 2.2]}, strip) == [0.9, 1.2, 1.8, 2.1]
    assert suggested({"sequence": [2.0, 2.0, 2.0, 2.0]}, strip) == strip[-4:]
    assert suggested({}, strip) == [0.1, 0.6, 1.5, 2.1]
    assert suggested({}, strip[:3]) == strip[:3]


def test_time_never_passes_the_end():
    a = {"live": {"duration": 2.0}}
    assert clamp_time(a, 9) == 1.92 and clamp_time(a, -1) == 0


def test_pieces_are_what_gets_drawn():
    im = {"original": "o", "work": "w", "thumb": "t", "width": 3, "height": 4}
    base = {
        "id": "p1",
        "pages": [1],
        "rect": (0, 0, 10, 10),
        "photo_id": "A",
        "image": im,
        "crop": (0, 0, 1, 1),
        "fit": "cover",
        "size": "large",
        "role": "body",
        "scene": None,
        "dpi": 300,
        "kept": 1,
    }
    one = PhotoElement.model_validate(base)
    assert one.pieces() == [one]
    f = {"t": 1, "rect": (0, 0, 4, 4), "image": {**im, "original": "f"}, "crop": (0, 0, 1, 0.5), "dpi": 200}
    got = PhotoElement.model_validate({**base, "frames": [f, f]}).pieces()
    assert [(p.id, p.image.original, p.rect[2], p.frames) for p in got] == [("p1-0", "f", 4, []), ("p1-1", "f", 4, [])]
