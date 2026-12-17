"""Mapeo de beats a planos y cálculo de N."""

import pytest

from resumen.core.errors import UserError
from resumen.video.timeline.plan import choose_segment, make_plan, plan_shots, shot_frames

MUSIC = {"full_song_max_s": 180}
PLANS = {"max_shot_s": 6.0, "max_stretch": 2.5, "off_bar_cost": 0.15}
VAC = {"beats_options": [2, 4, 6, 8], "shot_seconds": [1.5, 3.2], "min_shot_s": 0.8, "max_shot_s": 4.5}
FEL = {"beats_options": [4, 8, 12], "shot_seconds": [2.5, 4.0], "min_shot_s": 1.5, "max_shot_s": 5.5}


def song(bpm=120.0, duration=200.0, phase=0, intro_end=0.0, energy=None, offset=0.13):
    """Análisis sintético con tempo constante (offset no múltiplo del fotograma a 30 fps)."""
    period = 60 / bpm
    beats = [round(offset + i * period, 4) for i in range(int((duration - offset) / period))]
    hz = 10
    e = energy or (lambda t: 0.5)
    return {
        "beats": beats,
        "downbeat_phase": phase,
        "intro_end": intro_end,
        "duration": duration,
        "energy_hz": hz,
        "energy": [e(i / hz) for i in range(int(duration * hz))],
    }


def test_segment_starts_and_ends_on_downbeats_near_target():
    a = song(phase=1, intro_end=12.0)
    start, end = choose_segment(a, 60, MUSIC)
    assert (start - 1) % 4 == 0 and (end - 1) % 4 == 0
    assert a["beats"][start] <= 12.0 < a["beats"][start + 4]  # arranca en el último downbeat antes de la intro
    assert abs((a["beats"][end] - a["beats"][start]) - 60) <= 2.0  # medio compás a 120 BPM = 1 s


def test_segment_moves_earlier_when_target_does_not_fit():
    a = song(duration=70.0, intro_end=30.0)
    start, end = choose_segment(a, 60, MUSIC)
    assert a["beats"][end] - a["beats"][start] >= 58


def test_full_song_is_capped():
    a = song(duration=400.0)
    start, end = choose_segment(a, None, MUSIC)
    assert a["beats"][end] - a["beats"][start] <= 181


def test_shots_are_contiguous_whole_beats_from_options():
    a = song()
    start, end = choose_segment(a, 60, MUSIC)
    shots = plan_shots(a, start, end, VAC, PLANS)
    assert shots[0][0] == start and shots[-1][1] == end
    assert all(x[1] == y[0] for x, y in zip(shots, shots[1:]))
    # Todos de opciones válidas salvo, como mucho, el último (absorbe el resto)
    assert all(b - a_ in VAC["beats_options"] for a_, b in shots[:-1])


def test_cuts_land_on_beat_frames_and_total_is_exact():
    a = song(bpm=123.0)
    plan = make_plan(a, VAC, 60, MUSIC, PLANS)
    frames = shot_frames(a, plan, 30)
    t0 = a["beats"][plan.start]
    beat_frames = {round((b - t0) * 30) for b in a["beats"]}
    assert frames[0][0] == 0
    assert all(f in beat_frames for pair in frames for f in pair)
    assert all(x[1] == y[0] for x, y in zip(frames, frames[1:]))
    assert frames[-1][1] == round((a["beats"][plan.end] - t0) * 30)


def test_n_for_flat_energy_matches_target_shot_length():
    # Energía plana → objetivo a mitad de rango (2,35 s) → a 120 BPM, planos de 4 beats (2 s)
    a = song(bpm=120.0)
    plan = make_plan(a, VAC, 60, MUSIC, PLANS)
    assert {b - a_ for a_, b in plan.shots[:-1]} == {4}
    assert plan.n == 30


def test_more_energy_means_shorter_shots():
    # Primera mitad tranquila, segunda intensa
    a = song(bpm=120.0, energy=lambda t: 0.1 if t < 100 else 0.9)
    shots = plan_shots(a, 40, 360, VAC, PLANS)  # beats ~20 s → ~180 s
    calm = [b - a_ for a_, b in shots if a["beats"][a_] < 95]
    intense = [b - a_ for a_, b in shots if a["beats"][a_] > 105]
    assert sum(calm) / len(calm) > sum(intense) / len(intense)


def test_felicitacion_uses_calmer_cuts():
    a = song(bpm=120.0)
    vac = make_plan(a, VAC, 60, MUSIC, PLANS)
    fel = make_plan(a, FEL, 60, MUSIC, PLANS)
    assert fel.n < vac.n
    assert all(b - a_ >= 4 for a_, b in fel.shots)


def test_n_respects_available_photos_by_stretching():
    a = song(bpm=120.0)
    plan = make_plan(a, VAC, 60, MUSIC, PLANS, max_shots=18)
    assert plan.n <= 18 and plan.stretch > 1
    # La duración no cambia: se alargan los planos
    assert a["beats"][plan.end] - a["beats"][plan.start] >= 58


def test_video_is_shortened_only_as_last_resort():
    a = song(bpm=120.0)
    plan = make_plan(a, VAC, 60, MUSIC, PLANS, max_shots=5)
    assert plan.n <= 5
    assert any("acortado" in n for n in plan.notes)


def test_title_forces_long_first_shot():
    a = song(bpm=120.0, energy=lambda t: 1.0)
    plan = make_plan(a, VAC, 30, MUSIC, PLANS, first_min_beats=4, last_min_beats=4)
    assert plan.shots[0][1] - plan.shots[0][0] >= 4
    assert plan.shots[-1][1] - plan.shots[-1][0] >= 4


def test_no_photos_is_an_error():
    with pytest.raises(UserError, match="ninguna foto válida"):
        make_plan(song(), VAC, 60, MUSIC, PLANS, max_shots=0)
