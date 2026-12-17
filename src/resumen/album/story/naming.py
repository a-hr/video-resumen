"""Cómo se llaman capítulos y escenas."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from datetime import datetime

from resumen.core.dates import MONTHS_SHORT
from resumen.core.text import fold_name


def slug(s: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in fold_name(s)).strip("-") or "x"


def time_label(items: list[dict]) -> str:
    a, b = datetime.fromisoformat(items[0]["taken_at"]), datetime.fromisoformat(items[-1]["taken_at"])
    if a.date() == b.date():
        return f"{a.day} {MONTHS_SHORT[a.month - 1]} · {a:%H:%M}–{b:%H:%M}"
    if a.month == b.month:
        return f"{a.day}–{b.day} {MONTHS_SHORT[a.month - 1]}"
    return f"{a.day} {MONTHS_SHORT[a.month - 1]} – {b.day} {MONTHS_SHORT[b.month - 1]}"


def alias_geo(geo: dict, aliases: dict[str, str]) -> dict:
    """Nombres de `place_aliases` también en zonas y monumentos (GeoNames solo tiene algunos en
    inglés o alemán). Se aplica a cada foto, antes de votar los nombres."""
    out = {k: aliases.get(v, v) if k in ("area", "town", "landmark") else v for k, v in geo.items()}
    if out.get("famous"):
        out["famous"] = [aliases.get(n, n) if isinstance(n, str) else n for n in out["famous"]]
    return out


def top_landmark(geos: list[dict]) -> tuple[str | None, float]:
    """(monumento más repetido, fracción de fotos junto a él)."""
    c = Counter(g.get("landmark") for g in geos if g.get("landmark"))
    if not c:
        return None, 0.0
    name, n = c.most_common(1)[0]
    return name, n / len(geos)


def top_famous(geos: list[dict], skip: set[str]) -> tuple[str | None, float]:
    """(monumento famoso con más fotos a su alcance, fracción). A igualdad, el más conocido
    (cada foto los trae ordenados por fama)."""
    votes: Counter = Counter()
    rank: dict[str, int] = {}
    for g in geos:
        for k, name in enumerate(g.get("famous") or ()):
            if fold_name(name) not in skip:
                votes[name] += 1
                rank[name] = rank.get(name, 0) + k
    if not votes:
        return None, 0.0
    name = max(votes, key=lambda n: (votes[n], -rank[n]))
    return name, votes[name] / len(geos)


def scene_title(
    geos: list[dict],
    avoid: str | Iterable[str] | None,
    ncfg: dict,
    fallbacks: tuple[Callable[[], str | None], ...] = (),
) -> str | None:
    """Título de una escena a partir de los lugares de sus fotos.

    1. Un monumento famoso junto al que se hizo buena parte de la escena (Coliseo:
       `famous` de cada foto), o el monumento en el que se hizo casi toda (Galería
       Uffizi). Plazas, parques o puentes no titulan solo por ser famosos: se pasa por
       ellos (el Rossio no debe tapar a la Baixa).
    2. El barrio o pueblo más repetido (Alfama, Trastevere).
    3. Un monumento menor si se repite bastante; después, `fallbacks` (ciudad, pueblo).
    Nunca devuelve un nombre de `avoid` (el del capítulo: «Siena» dentro de «Siena» no dice
    nada; o el de otra escena del capítulo).
    """
    skip = {fold_name(a) for a in ([avoid] if isinstance(avoid, str) else avoid or ())}
    lm, share = top_landmark(geos)
    famous, f_share = top_famous(geos, skip)
    cands = [
        lambda: famous if f_share >= ncfg["landmark_title_share"] else None,
        lambda: lm if share >= ncfg["landmark_at_share"] else None,
        lambda: mode_name([g.get("area") for g in geos]),
        lambda: lm if share >= ncfg["landmark_often_share"] else None,
        *fallbacks,
    ]
    for cand in cands:
        name = cand()
        if name and fold_name(name) not in skip:
            return name
    return None


def mode_name(values: list[str | None], min_share: float = 0.0) -> str | None:
    """El valor más frecuente (ignorando None) si lo comparte al menos `min_share` del total."""
    c = Counter(v for v in values if v)
    if not c:
        return None
    name, n = c.most_common(1)[0]
    return name if n / len(values) >= min_share else None
