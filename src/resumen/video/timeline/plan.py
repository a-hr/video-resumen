"""Planificación del montaje sobre la rejilla de beats (lógica pura, testeable).

- Tramo de la canción: empieza en un downbeat tras la intro y termina en un downbeat.
- Planos: cada uno dura un número entero de beats; más cortos donde hay más energía.
- N (número de planos) sale de aquí y es lo que se le pide a la selección.
- Todos los cortes caen en un beat, redondeado al fotograma.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from resumen.core.errors import UserError


@dataclass
class Plan:
    start: int  # índice del beat donde empieza (downbeat)
    end: int  # índice del beat donde termina (downbeat)
    shots: list[tuple[int, int]]  # (beat inicial, beat final) de cada plano
    stretch: float = 1.0  # >1 si hubo que alargar planos por falta de fotos
    notes: list[str] = field(default_factory=list)

    @property
    def n(self) -> int:
        return len(self.shots)


def energy_at(analysis: dict, t0: float, t1: float) -> float:
    """Energía media (0–1) entre dos instantes de la canción."""
    e = analysis["energy"]
    hz = analysis["energy_hz"]
    a, b = int(t0 * hz), max(int(t0 * hz) + 1, int(t1 * hz))
    seg = e[a:b] or e[-1:]
    return float(np.mean(seg))


def segment_energy_scale(analysis: dict, t0: float, t1: float) -> tuple[float, float]:
    """Percentiles 10 y 90 de la energía dentro del tramo: la intensidad se juzga
    respecto al propio tramo, no a toda la canción (si no, una intro suave hace que
    todo lo demás parezca «intenso»)."""
    hz = analysis["energy_hz"]
    seg = analysis["energy"][int(t0 * hz) : int(t1 * hz)] or analysis["energy"]
    return float(np.percentile(seg, 10)), float(np.percentile(seg, 90))


def relative_energy(raw: float, scale: tuple[float, float]) -> float:
    """Energía 0–1 dentro de esa escala; en un tramo plano, a medias."""
    lo, hi = scale
    return 0.5 if hi - lo < 0.05 else min(1.0, max(0.0, (raw - lo) / (hi - lo)))


def downbeats(analysis: dict) -> list[int]:
    """Índices de los beats que empiezan compás (de cuatro)."""
    return list(range(analysis["downbeat_phase"], len(analysis["beats"]), 4))


def choose_segment(analysis: dict, target_s: float | None, cfg_music: dict) -> tuple[int, int]:
    """(beat inicial, beat final), ambos downbeats.

    target_s=None → canción entera (hasta full_song_max_s). Si no, se arranca en el downbeat
    más cercano antes del final de la intro, para no gastar el vídeo en ella.
    """
    beats = analysis["beats"]
    downs = downbeats(analysis)
    last_t = beats[-1]

    if target_s is None:
        start = downs[0]
        target_s = min(cfg_music["full_song_max_s"], last_t - beats[start])
    else:
        intro = analysis["intro_end"]
        before = [d for d in downs if beats[d] <= intro + 1e-6]
        start = before[-1] if before else downs[0]
        # Si desde ahí no cabe la duración pedida, arrancar antes
        while beats[start] + target_s > last_t and start - 4 >= downs[0]:
            start -= 4
    goal = beats[start] + target_s
    after = [d for d in downs if d > start]
    if not after:
        return start, len(beats) - 1
    end = min(after, key=lambda d: (abs(beats[d] - goal) + (0.25 if beats[d] > goal else 0.0), d))
    return start, end


def _beats_dur(beats: list[float], i: int, k: int) -> float:
    if i + k < len(beats):
        return beats[i + k] - beats[i]
    period = beats[-1] - beats[-2]
    return (len(beats) - 1 - i) * period + (i + k - len(beats) + 1) * period


def plan_shots(
    analysis: dict,
    start: int,
    end: int,
    template: dict,
    tcfg: dict,
    stretch: float = 1.0,
    first_min_beats: int = 0,
    last_min_beats: int = 0,
) -> list[tuple[int, int]]:
    """Trocea [start, end] en planos de k beats (k de template.beats_options).

    La duración objetivo de cada plano va de shot_seconds[1] (tranquilo) a shot_seconds[0]
    (intenso) según la energía local, multiplicada por `stretch`.
    """
    beats = analysis["beats"]
    intense_s, calm_s = template["shot_seconds"]
    min_s = template["min_shot_s"]
    max_s = min(template["max_shot_s"] * max(1.0, stretch), tcfg["max_shot_s"])
    options = sorted(template["beats_options"])
    scale = segment_energy_scale(analysis, beats[start], beats[end])

    def target(i: int) -> float:
        energy = relative_energy(energy_at(analysis, beats[i], beats[i] + 2.0), scale)
        return (calm_s - (calm_s - intense_s) * energy) * stretch

    def length(i: int) -> int:
        """Beats del plano que empieza en i: lo más cerca del objetivo y, a ser posible, hasta un downbeat."""
        wanted = target(i)

        def cost(k: int) -> float:
            off_bar = tcfg["off_bar_cost"] if (i + k - analysis["downbeat_phase"]) % 4 else 0.0
            return abs(_beats_dur(beats, i, k) - wanted) + off_bar

        fits = [k for k in options if min_s <= _beats_dur(beats, i, k) <= max_s] or options[:1]
        return min(fits, key=lambda k: (cost(k), k))

    shots: list[tuple[int, int]] = []
    i = start
    while i < end:
        k = length(i)
        if not shots and first_min_beats:
            k = max(k, first_min_beats)
        # Sin dejar un último plano diminuto: se lo come este
        if i + k > end or (i + k < end and beats[end] - beats[i + k] < min_s):
            k = end - i
        shots.append((i, i + k))
        i += k
    if last_min_beats and len(shots) > 1 and shots[-1][1] - shots[-1][0] < last_min_beats:
        shots[-2:] = [(shots[-2][0], end)]
    return shots


def make_plan(
    analysis: dict,
    template: dict,
    target_s: float | None,
    cfg_music: dict,
    tcfg: dict,
    max_shots: int | None = None,
    first_min_beats: int = 0,
    last_min_beats: int = 0,
) -> Plan:
    """Tramo + planos. Si hay menos fotos que planos, alarga los planos (stretch) y, como
    último recurso, acorta el vídeo por compases."""
    if max_shots is not None and max_shots < 1:
        raise UserError("No hay ninguna foto válida para el vídeo: fija alguna o añade más a la carpeta.")
    start, end = choose_segment(analysis, target_s, cfg_music)
    stretch, notes = 1.0, []

    def shots_until(end: int) -> list[tuple[int, int]]:
        return plan_shots(analysis, start, end, template, tcfg, stretch, first_min_beats, last_min_beats)

    shots = shots_until(end)
    while max_shots is not None and len(shots) > max_shots and stretch < tcfg["max_stretch"]:
        stretch = round(stretch + 0.1, 2)
        shots = shots_until(end)
    if stretch > 1:
        notes.append(f"Planos alargados ×{stretch} por falta de fotos")
    while max_shots is not None and len(shots) > max_shots and end - start > 8:
        end -= 4
        shots = shots_until(end)
        if len(shots) <= max_shots:
            notes.append("Vídeo acortado por falta de fotos")
    return Plan(start, end, shots, stretch, notes)


def to_frame(t: float, fps: int) -> int:
    return int(round(t * fps))


def shot_frames(analysis: dict, plan: Plan, fps: int) -> list[tuple[int, int]]:
    """(fotograma inicial, final) de cada plano, relativos al inicio del vídeo."""
    beats = analysis["beats"]
    t0 = beats[plan.start]
    return [(to_frame(beats[a] - t0, fps), to_frame(beats[b] - t0, fps)) for a, b in plan.shots]
