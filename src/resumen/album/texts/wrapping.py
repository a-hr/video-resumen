"""Partir un texto en líneas equilibradas y buscar el cuerpo con el que cabe (puro)."""

from __future__ import annotations

import math
import re
from collections.abc import Callable

from .defaults import SEP, SHORT_WORDS

EPS = 1e-9
_SPACES = re.compile(r"[^\S\u00a0]+")  # blancos salvo el de no separación

Measure = Callable[[str], float]


def squash(s: str) -> str:
    """Espacios normalizados sin perder los de no separación: `fmt_number` los pone entre
    grupos de cifras («12 345») para que una línea no se parta ahí (`str.split()` los quitaría)."""
    return _SPACES.sub(" ", s).strip(" \u00a0")


def cents(pt: float) -> float:
    """Cuerpo a la centésima inferior: el contrato guarda 2 decimales y redondear hacia
    arriba podría hacer que un texto medido justo al ancho se saliera."""
    return math.floor(pt * 100 + 1e-6) / 100


def largest_fit(lo: float, hi: float, lines_at: Callable[[float], list[str] | None]) -> tuple[float, list[str]] | None:
    """Mayor cuerpo en [lo, hi] con composición válida (monótono): `hi` tal cual si vale (en formatos
    escalados los cuerpos no son de décimas: 46 × 2/3 = 30,67); si no, en décimas de pt."""
    top = cents(hi)
    if top >= lo - EPS and (lines := lines_at(top)) is not None:
        return top, lines
    a, b = math.ceil(lo * 10 - 1e-6), math.floor(hi * 10 + 1e-6)
    if a > b or (best := lines_at(a / 10)) is None:
        return None
    while a < b:
        m = (a + b + 1) // 2
        if (lines := lines_at(m / 10)) is None:
            b = m - 1
        else:
            a, best = m, lines
    return a / 10, best


def wrap_text(text: str, limit: float, measure: Measure, short_word_penalty: float) -> list[str]:
    """Líneas equilibradas: el mínimo nº de líneas de anchura ≤ `limit` y, con ese número, el reparto
    cuya línea más larga es más corta (evitando acabar línea en «de», «la»…).

    Las listas con « · » («Venecia · Bolonia · Siena · Florencia») se parten entre elementos y el
    separador desaparece en el corte, como haría un maquetista; solo si un elemento no cabe entero
    se parte por palabras. Los saltos explícitos («\\n») se respetan. Una palabra que no cabe sola
    queda en su línea, más ancha.
    """
    out: list[str] = []
    for para in text.split("\n"):
        out += _wrap_paragraph(squash(para), limit, measure, short_word_penalty)
    return out


def _wrap_paragraph(para: str, limit: float, measure: Measure, penalty: float) -> list[str]:
    if SEP in para:
        items = para.split(SEP)
        if all(measure(it) <= limit + EPS for it in items):
            return _balance(items, SEP, limit, measure, 0.0)
    # Por palabras; el «·» va pegado a la palabra anterior (nunca empieza línea) y, si
    # queda al final de una, se quita.
    dot = SEP.strip()
    words: list[str] = []
    for w in para.split(" "):
        if w == dot and words:
            words[-1] += " " + w
        elif w:
            words.append(w)
    if len(words) <= 1:
        return [para]
    return [line.removesuffix(" " + dot) for line in _balance(words, " ", limit, measure, penalty)]


def _balance(units: list[str], joiner: str, limit: float, measure: Measure, penalty: float) -> list[str]:
    """Reparte `units` en el mínimo nº de líneas de anchura ≤ `limit` y, con ese número, minimiza la
    línea más larga (programación dinámica). Una línea de varias unidades nunca pasa del límite; una
    unidad sola más ancha va en su propia línea. Acabar línea en palabra corta cuenta como una
    línea `penalty` más larga."""
    n = len(units)

    def width(i: int, j: int) -> float:
        return measure(joiner.join(units[i:j]))

    # Nº mínimo de líneas (voraz)…
    k, i = 0, 0
    while i < n:
        j = i + 1
        while j < n and width(i, j + 1) <= limit + EPS:
            j += 1
        k, i = k + 1, j
    if k == 1:
        return [joiner.join(units)]
    # …y el reparto equilibrado en k líneas
    avg = width(0, n) / k

    def cost(i: int, j: int) -> float:
        w = width(i, j)
        if w > limit + EPS and j - i > 1:
            return math.inf
        short = penalty and j < n and units[j - 1].lower().strip(",.;:") in SHORT_WORDS
        return max(w, avg) * (1 + penalty) if short else w

    best = [[math.inf] * (n + 1) for _ in range(k + 1)]
    cut = [[0] * (n + 1) for _ in range(k + 1)]
    best[0][0] = 0.0
    for line in range(1, k + 1):
        for j in range(1, n + 1):
            for i in range(line - 1, j):
                if best[line - 1][i] == math.inf:
                    continue
                c = max(best[line - 1][i], cost(i, j))
                if c < best[line][j] - 1e-12:
                    best[line][j], cut[line][j] = c, i
    out, j = [], n
    for line in range(k, 0, -1):
        i = cut[line][j]
        out.append(joiner.join(units[i:j]))
        j = i
    return out[::-1]
