"""Momentos del viaje y reparto de cupos entre ellos (puro, testeado)."""

from __future__ import annotations

from datetime import datetime, timedelta

from resumen.core.geo import haversine_km


def build_moments(items: list[dict], cfg: dict, max_moments: int | None = None) -> list[list[int]]:
    """Agrupa fotos (ya en orden cronológico) en momentos.

    Cada item necesita `ts`, `taken_at` (ISO con zona) y `gps` (o None). Se corta cuando:
      - hay un hueco de más de `moment_gap_minutes`;
      - cambia el día (el día empieza a las `day_start_hour`);
      - hay un salto de más de `moment_gps_km` con al menos `moment_gps_min_gap_minutes` de hueco.
    Si salen más de `max_moments`, se fusionan los momentos contiguos con menor hueco.
    """
    if not items:
        return []
    gap_s = cfg["moment_gap_minutes"] * 60
    gps_gap_s = cfg["moment_gps_min_gap_minutes"] * 60
    shift = timedelta(hours=cfg["day_start_hour"])

    def day(it: dict):
        return (datetime.fromisoformat(it["taken_at"]) - shift).date()

    moments: list[list[int]] = [[0]]
    gaps: list[float] = []  # hueco antes de cada momento (a partir del segundo)
    for i in range(1, len(items)):
        prev, cur = items[i - 1], items[i]
        dt = cur["ts"] - prev["ts"]
        km = haversine_km(prev.get("gps"), cur.get("gps"))
        cut = dt > gap_s or day(cur) != day(prev) or (km is not None and km > cfg["moment_gps_km"] and dt > gps_gap_s)
        if cut:
            moments.append([i])
            gaps.append(dt)
        else:
            moments[-1].append(i)

    if max_moments:
        max_moments = max(1, max_moments)
        while len(moments) > max_moments:
            k = min(range(len(gaps)), key=lambda j: gaps[j])
            moments[k] = moments[k] + moments.pop(k + 1)
            gaps.pop(k)
    return moments


def allocate(counts: list[int], n: int, floors: list[int] | None = None, power: float = 1.0) -> list[int]:
    """Reparte n planos entre momentos en proporción a `counts` (elevado a `power`).

    power=1 es proporcional estricto; power<1 suaviza para que un momento con muchas
    fotos (p. ej. una sesión de poses) no acapare el vídeo.

    - Mínimo 1 por momento con fotos (o `floors[i]` si es mayor, p. ej. fotos fijadas).
    - Nunca más que `counts[i]`.
    - La suma es n siempre que sea posible (si no hay fotos suficientes, la suma es sum(counts)).
    Reparto tipo «mayor resto», resuelto de forma voraz y determinista.
    """
    m = len(counts)
    floors = floors or [0] * m
    caps = list(counts)
    q = [min(caps[i], max(floors[i], 1 if caps[i] > 0 else 0)) for i in range(m)]
    total = sum(counts)
    n = min(n, total)
    weights = [c**power if c > 0 else 0.0 for c in counts]
    wsum = sum(weights)
    ideal = [n * w / wsum if wsum else 0 for w in weights]
    while sum(q) < n:
        i = max((i for i in range(m) if q[i] < caps[i]), key=lambda i: (ideal[i] - q[i], counts[i], -i))
        q[i] += 1
    while sum(q) > n:
        reducible = [i for i in range(m) if q[i] > max(floors[i], 1 if caps[i] > 0 else 0)]
        if not reducible:  # los mínimos ya superan n: quitar a los momentos más pequeños
            reducible = [i for i in range(m) if q[i] > floors[i]]
            if not reducible:
                break
        i = max(reducible, key=lambda i: (q[i] - ideal[i], -counts[i], i))
        q[i] -= 1
    return q
