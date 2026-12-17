"""Cortes y fundidos entre planos."""

from __future__ import annotations

CUT = {"type": "cut", "duration": 0.0}


def transitions(
    moments: list[int | None], durations: list[float], template: dict, tcfg: dict, beat_period: float
) -> list[dict]:
    """Corte seco por defecto; fundido en cambios de momento o cada N planos si la plantilla lo pide.

    Dura `crossfade_beats` beats (musical), dentro de los límites de la configuración y sin
    comerse demasiado del plano más corto.
    """
    beats = template.get("crossfade_beats") or 0
    if not beats:
        return [dict(CUT) for _ in moments]
    shortest, longest = tcfg["crossfade_s"]
    length = min(longest, max(shortest, beats * beat_period))
    every = template.get("every_n")
    out = [dict(CUT)]
    for k in range(1, len(moments)):
        new_moment = template.get("at_moment_change") and moments[k] != moments[k - 1]
        if new_moment or (every and k % every == 0):
            limit = tcfg["crossfade_max_share"] * min(durations[k - 1], durations[k])
            out.append({"type": "crossfade", "duration": round(min(length, limit), 3)})
        else:
            out.append(dict(CUT))
    return out
