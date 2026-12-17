"""Reparto de pliegos entre capítulos."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass
class ChapterLoad:
    """Lo que un capítulo tiene para su cuerpo: fotos obligadas y reservas."""

    must: int
    reserves: int
    spreads: int  # pliegos de cuerpo asignados (sin la apertura; 0 = solo apertura)
    panorama: bool = False  # su única foto es tan apaisada que llena un pliego sola
    pinned: int = 0  # fijadas (entre las obligadas): nunca deberían quedarse sin sitio
    locked: int = 0  # pliegos fijados por el usuario, aparte: sus fotos no cuentan en lo anterior
    low: int = 0  # con pliegos fijados: mínimo y máximo de pliegos que admiten los huecos
    high: int | None = None  # entre ellos (ver `loose_runs`)


def balance_spreads(loads: list[ChapterLoad], max_per_page: int) -> tuple[list[int], int]:
    """Reparte de nuevo los pliegos de cuerpo para que cada capítulo pueda llenarlos.

    Una página necesita al menos una foto: un capítulo con menos fotos (elegidas + reservas)
    que páginas cede pliegos al que esté más apretado (más fotos obligadas por página); uno
    con más obligadas de las que caben (`max_per_page` por página) los recibe primero. Si
    nadie puede usarlos, se quitan (el libro tendrá menos páginas).

    Al final, las fijadas: un capítulo cuyas fijadas no caben en sus pliegos (story le dio
    solo la apertura cuando faltan páginas para todos, y el usuario fijó fotos en él) toma
    pliegos del que mejor pueda cederlos sin dejar fuera fijadas propias. Devuelve
    (pliegos por capítulo, pliegos quitados).
    """
    spreads = [ld.spreads for ld in loads]
    removed = 0

    def room(k: int) -> int:  # pliegos que el capítulo k puede llenar como mucho
        if loads[k].high is not None:
            return loads[k].high
        n = loads[k].must + loads[k].reserves
        if n == 1:  # una sola foto: un pliego panorámico si lo es; si no, no hay cuerpo
            return int(loads[k].panorama)
        return n // 2

    def pressure(k: int) -> float:  # fotos obligadas por página
        return loads[k].must / max(1, 2 * (spreads[k] - loads[k].locked))

    surplus = 0
    for k in range(len(loads)):
        cap = max(0, room(k))
        if spreads[k] > cap:
            surplus += spreads[k] - cap
            spreads[k] = cap
    # Primero, a los que no caben (más obligadas que huecos); luego, al más apretado
    while surplus:
        cands = [k for k in range(len(loads)) if spreads[k] < room(k)]
        if not cands:
            removed, surplus = surplus, 0
            break
        k = max(cands, key=lambda j: (pressure(j) > max_per_page, pressure(j), -j))
        spreads[k] += 1
        surplus -= 1

    def need(k: int) -> int:  # pliegos para que quepan todas sus fijadas
        return min(room(k), max(loads[k].low, math.ceil(loads[k].pinned / (2 * max_per_page))))

    for k in range(len(loads)):
        while spreads[k] < need(k):
            donors = [j for j in range(len(loads)) if j != k and spreads[j] > max(1, need(j))]
            if not donors:
                break
            j = min(donors, key=lambda j: (loads[j].must / (2 * (spreads[j] - 1)), j))
            spreads[j] -= 1
            spreads[k] += 1
    return spreads, removed
