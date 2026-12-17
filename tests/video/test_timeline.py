import random

from resumen.video.timeline.framing import cover_window, decide_fit, faces_focus, kenburns
from resumen.video.timeline.live import live_window, place_live_in_energy
from resumen.video.timeline.text_position import text_position
from resumen.video.timeline.transitions import transitions


def inside(rect):
    x, y, w, h = rect
    return x >= -1e-6 and y >= -1e-6 and x + w <= 1 + 1e-6 and y + h <= 1 + 1e-6


def test_cover_window_keeps_output_aspect():
    w, h = cover_window(3024, 4032, 1080, 1920)  # foto 3:4 en vídeo 9:16
    assert abs((w * 3024) / (h * 4032) - 1080 / 1920) < 1e-6 and h == 1.0


def test_fit_uses_blur_pad_for_opposite_orientation():
    assert decide_fit(3024, 4032, 1080, 1920, 0.6) == "cover"  # vertical en vertical
    assert decide_fit(4032, 3024, 1080, 1920, 0.6) == "blur_pad"  # horizontal en vertical
    assert decide_fit(3024, 4032, 1920, 1080, 0.6) == "blur_pad"  # vertical en horizontal


def test_kenburns_is_deterministic_and_stays_inside_the_image():
    for seed in range(50):
        kb1 = kenburns(random.Random(seed), 3024, 4032, 1080, 1920, "cover", (0.9, 0.1), (1.0, 1.08))
        kb2 = kenburns(random.Random(seed), 3024, 4032, 1080, 1920, "cover", (0.9, 0.1), (1.0, 1.08))
        assert kb1 == kb2
        assert inside(kb1["start"]) and inside(kb1["end"])
        zoom = kb1["start"][2] / kb1["end"][2]
        assert 1 / 1.081 <= zoom <= 1.081


def test_kenburns_small_window_is_nested_inside_the_big_one():
    for seed in range(50):
        for fit, dims in (("cover", (3024, 4032)), ("blur_pad", (4032, 3024))):
            kb = kenburns(random.Random(seed), *dims, 1080, 1920, fit, (0.95, 0.05), (1.0, 1.08))
            big, small = sorted((kb["start"], kb["end"]), key=lambda r: -r[2])
            assert small[0] >= big[0] - 1e-4 and small[1] >= big[1] - 1e-4
            assert small[0] + small[2] <= big[0] + big[2] + 1e-4 and small[1] + small[3] <= big[1] + big[3] + 1e-4


def test_kenburns_pans_towards_faces():
    kb = kenburns(random.Random(1), 4000, 4000, 1080, 1080, "cover", (0.8, 0.5), (1.0, 1.08))
    assert any(x + w / 2 > 0.5 for x, _, w, _ in (kb["start"], kb["end"]))


def test_faces_focus_weights_by_size():
    fx, fy = faces_focus([[0.1, 0.1, 0.1, 0.1, 0.9], [0.7, 0.7, 0.2, 0.2, 0.9]])
    assert fx > 0.5 and fy > 0.5
    assert faces_focus([]) is None


def test_live_window_picks_the_most_moving_part():
    curve = [0.0] * 10 + [1.0] * 10  # el movimiento está en el segundo segundo (10 Hz)
    a, b, speed = live_window(3.0, 1.0, curve, 10, 0.7, 0.05)
    assert speed == 1.0 and abs((b - a) - 1.0) < 1e-6 and a >= 0.9


def test_live_window_slows_down_or_gives_up():
    assert live_window(2.0, 2.5, [0.1] * 20, 10, 0.7, 0.05)[2] < 1.0  # ralentiza
    assert live_window(1.0, 2.5, [0.1] * 10, 10, 0.7, 0.05) is None  # mejor foto fija


def test_live_photos_move_to_high_energy_shots_within_their_moment():
    order = ["a", "L", "b", "c"]
    energies = [0.1, 0.2, 0.9, 0.3]
    out = place_live_in_energy(order, energies, {"L"}, dict.fromkeys(order, 0), set())
    assert out == ["a", "b", "L", "c"]
    # Entre momentos distintos no se mueve nada
    out = place_live_in_energy(order, energies, {"L"}, {"a": 0, "L": 0, "b": 1, "c": 1}, set())
    assert out == order


TCFG = {"crossfade_s": [0.25, 0.9], "crossfade_max_share": 0.4}


def test_transitions_follow_template():
    durations = [2, 2, 2, 2]
    cuts = transitions([0, 0, 1, 1], durations, {"crossfade_beats": 0, "at_moment_change": True}, TCFG, 0.5)
    assert all(t["type"] == "cut" for t in cuts)
    t = transitions([0, 0, 1, 1], durations, {"crossfade_beats": 1, "at_moment_change": True}, TCFG, 0.5)
    assert [x["type"] for x in t] == ["cut", "cut", "crossfade", "cut"]
    t = transitions([0, 0, 0, 0], durations, {"crossfade_beats": 1, "every_n": 3}, TCFG, 0.5)
    assert [x["type"] for x in t] == ["cut", "cut", "cut", "crossfade"]


def test_crossfade_lasts_one_beat_within_limits():
    template = {"crossfade_beats": 1, "at_moment_change": True}

    def length(durations, beat):
        return transitions([0, 1], durations, template, TCFG, beat)[1]["duration"]

    assert length([2, 2], 0.6) == 0.6
    assert length([2, 2], 0.1) == 0.25 and length([3, 3], 2.0) == 0.9
    assert length([0.6, 2], 0.6) == 0.24  # nunca más del 40 % del plano más corto


FULL = {"start": [0, 0, 1, 1], "end": [0, 0, 1, 1]}


def test_text_goes_center_without_faces_in_the_middle():
    assert text_position([], FULL, "cover", 1000, 1000, 1000, 1000, 0.94) == "center"
    top_face = [[0.4, 0.05, 0.2, 0.15, 0.9]]
    assert text_position(top_face, FULL, "cover", 1000, 1000, 1000, 1000, 0.94) == "center"


def test_text_moves_away_from_faces():
    middle_face = [[0.4, 0.40, 0.2, 0.15, 0.9]]
    assert text_position(middle_face, FULL, "cover", 1000, 1000, 1000, 1000, 0.94) == "lower"
    middle_and_low = [[0.4, 0.40, 0.2, 0.15, 0.9], [0.1, 0.75, 0.2, 0.15, 0.9]]
    assert text_position(middle_and_low, FULL, "cover", 1000, 1000, 1000, 1000, 0.94) == "upper"
