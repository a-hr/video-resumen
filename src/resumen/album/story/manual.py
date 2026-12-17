"""Estructura cuando el usuario ha elegido las fotos a mano."""

from __future__ import annotations

import math

from resumen.album.edits.document import Edits


def manual_selection(ed: Edits) -> list[str] | None:
    """Fotos del modo manual (las fijadas o excluidas desde el CLI mandan), o None si es automático."""
    if ed.selection is None:
        return None
    ids = [*ed.selection, *(i for i, st in ed.photos.items() if st == "pinned")]
    return [i for i in dict.fromkeys(ids) if ed.photos.get(i) != "excluded"]


def manual_spreads(auto: list[int], counts: list[int], locked: list[tuple[int, int]], density: float) -> list[int]:
    """Pliegos por capítulo en modo manual: los del reparto, y los que pidan de más sus fotos.

    `counts`: fotos del cuerpo de cada capítulo (−1 = ni siquiera tiene apertura); `locked`:
    (pliegos fijados, fotos en ellos). Un capítulo al que se le añaden fotos crece en vez de
    apretarse por encima de `density` fotos por página; uno sin fotos no ocupa pliegos.
    """
    out = []
    for n_auto, n, (n_locks, n_in) in zip(auto, counts, locked):
        rest = max(0, n - n_in)
        need = n_locks + math.ceil(rest / (2 * density))
        out.append(0 if n < 0 else max(n_auto, 1 + need))
    return out


def text_for(texts: dict[str, str], kind: str, ids: list[str]) -> str | None:
    """Texto propio de un capítulo o escena: se guardó con el id de una de sus fotos."""
    return next((texts[k] for i in ids if (k := f"{kind}:{i}") in texts), None)
