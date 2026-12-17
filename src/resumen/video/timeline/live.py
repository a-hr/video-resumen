"""Qué tramo de cada clip Live se usa y en qué planos."""

from __future__ import annotations

from collections.abc import Callable


def live_window(
    clip_dur: float, shot_dur: float, curve: list[float], curve_hz: float, min_speed: float, end_margin: float
) -> tuple[float, float, float] | None:
    """(entrada, salida, velocidad) dentro del clip, o None si no da para el plano.

    Si el clip es más largo que el plano, se elige el tramo con más movimiento; si es algo
    más corto, se ralentiza (hasta min_speed); si no llega, mejor la foto fija.
    """
    usable = max(0.0, clip_dur - end_margin)
    if usable >= shot_dur:
        steps = int((usable - shot_dur) * curve_hz) + 1
        n = max(1, int(round(shot_dur * curve_hz)))
        best_a, best_v = 0.0, -1.0
        for s in range(steps):
            seg = curve[s : s + n] or [0.0]
            v = sum(seg) / len(seg)
            mid_bias = -abs((s / curve_hz + shot_dur / 2) - usable / 2) * 1e-4  # empate → centro
            if v + mid_bias > best_v:
                best_a, best_v = s / curve_hz, v + mid_bias
        a = min(best_a, usable - shot_dur)
        return round(a, 3), round(a + shot_dur, 3), 1.0
    if usable >= shot_dur * min_speed:
        return 0.0, round(usable, 3), round(usable / shot_dur, 3)
    return None


def place_live_in_energy(
    order: list[str],
    energies: list[float],
    live: set[str],
    moment_of: dict[str, int],
    fixed: set[str],
    sim: Callable[[str, str], float] | None = None,
    max_cos: float = 1.0,
) -> list[str]:
    """Dentro de cada momento, lleva las Live Photos a los planos de más energía.

    El orden entre momentos no cambia; si el cambio deja dos planos muy parecidos
    seguidos, ese momento se queda en orden cronológico.
    """
    out = list(order)

    def violations(seq: list[str]) -> int:
        return sum(1 for a, b in zip(seq, seq[1:]) if sim and sim(a, b) > max_cos)

    i = 0
    while i < len(out):
        if out[i] in fixed:
            i += 1
            continue
        m, j = moment_of.get(out[i]), i
        while j < len(out) and out[j] not in fixed and moment_of.get(out[j]) == m:
            j += 1
        block, slots = out[i:j], list(range(i, j))
        lives = [p for p in block if p in live]
        if lives and len(lives) < len(block):
            best = set(sorted(slots, key=lambda s: (-energies[s], s))[: len(lives)])
            li, oi = iter(lives), iter(p for p in block if p not in live)
            new = [next(li) if s in best else next(oi) for s in slots]
            trial = out[:i] + new + out[j:]
            if violations(trial) <= violations(out):
                out = trial
        i = j
    return out
