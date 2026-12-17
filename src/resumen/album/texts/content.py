"""Qué dice cada texto: fechas, pies, resumen y colofón."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from datetime import datetime

from resumen.core.dates import MONTHS, MONTHS_SHORT

from .defaults import SEP

NBSP = "\u00a0"  # Montserrat no trae el espacio fino (U+202F): saldría un recuadro


def roman(n: int) -> str:
    """Número romano (1–3999)."""
    if not 0 < n < 4000:
        raise ValueError(f"Número fuera de rango para romanos: {n}")
    out = []
    for value, sym in (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    ):
        q, n = divmod(n, value)
        out.append(sym * q)
    return "".join(out)


def fold_label(s: str | None) -> str:
    """Para comparar nombres: sin tildes, minúsculas y espacios normalizados."""
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(c for c in s if not unicodedata.combining(c)).lower().split())


def clean_place(name: str | None) -> str | None:
    """Nombre de lugar presentable: sin aclaraciones entre paréntesis de GeoNames
    («Piazza Grande (Via dell'Indipendenza)» → «Piazza Grande»)."""
    if not name:
        return None
    s = re.sub(r"\s*\([^)]*\)", "", unicodedata.normalize("NFC", name))
    return " ".join(s.split()) or None


def scene_label(scene: dict) -> str | None:
    """Rótulo de una escena (cabecera y mapa) o None si no tiene nombre propio."""
    if scene.get("generic"):
        return None
    return clean_place(scene.get("name"))


def fmt_number(x: float, decimals: int = 0) -> str:
    """Número a la española: coma decimal; miles con espacio desde 10 000 (RAE)."""
    s = f"{x:.{decimals}f}"
    ent, _, dec = s.partition(".")
    if len(ent.lstrip("-")) > 4:
        sign = "-" if ent.startswith("-") else ""
        digits = ent.lstrip("-")
        groups = []
        while digits:
            groups.insert(0, digits[-3:])
            digits = digits[:-3]
        ent = sign + NBSP.join(groups)
    return f"{ent},{dec}" if dec else ent


def fmt_km(km: float) -> str:
    return f"{fmt_number(km, 1) if km < 10 else fmt_number(round(km))} km"


def _plural(n: int, one: str, many: str) -> str:
    return f"{fmt_number(n)} {one if n == 1 else many}"


def _dt(value: str | datetime) -> datetime:
    """Hora local de la foto (la de su reloj), sin zona: es la que se imprime, y así se pueden
    comparar fotos con y sin zona horaria (el EXIF sin OffsetTimeOriginal de otra cámara llega
    sin ella y mezclarlas lanzaba TypeError al ordenar). Entre zonas distintas manda la hora de
    reloj de cada foto, la misma que se escribe en el pie."""
    dt = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return dt.replace(tzinfo=None)


def date_span(start: str | datetime, end: str | datetime, year: bool = True) -> str:
    """«3–9 de mayo de 2025», «31 de julio – 2 de agosto», «5 de mayo».

    Sin año (`year=False`) para los capítulos de un viaje de un solo año: ya lo dice la
    página de título. Si el tramo cruza de año, el año va siempre.
    """
    a, b = sorted((_dt(start), _dt(end)))
    if a.year != b.year:
        return f"{a.day} de {MONTHS[a.month - 1]} de {a.year} – {b.day} de {MONTHS[b.month - 1]} de {b.year}"
    tail = f" de {a.year}" if year else ""
    if a.date() == b.date():
        return f"{a.day} de {MONTHS[a.month - 1]}{tail}"
    if a.month == b.month:
        return f"{a.day}–{b.day} de {MONTHS[a.month - 1]}{tail}"
    return f"{a.day} de {MONTHS[a.month - 1]} – {b.day} de {MONTHS[b.month - 1]}{tail}"


def time_span(times: list[datetime], day_hours: float = 12) -> str | None:
    """«17:40», «17:40–18:05» (hora local de la foto) o «5–6 may» si abarca días."""
    if not times:
        return None
    a, b = min(times), max(times)
    if a.date() != b.date() and (b - a).total_seconds() > day_hours * 3600:
        if a.month == b.month:
            return f"{a.day}–{b.day} {MONTHS_SHORT[a.month - 1]}"
        return f"{a.day} {MONTHS_SHORT[a.month - 1]} – {b.day} {MONTHS_SHORT[b.month - 1]}"
    ta, tb = f"{a:%H:%M}", f"{b:%H:%M}"
    return ta if ta == tb else f"{ta}–{tb}"


def photo_place(geo: dict | None, max_chars: int = 32) -> str | None:
    """Lugar de una foto para el pie: el monumento junto al que se hizo; si no, su zona."""
    if not geo:
        return None
    for key in ("landmark", "area"):
        name = clean_place(geo.get(key))
        if name and len(name) <= max_chars:
            return name
    return None


def caption_parts(
    photos: list[dict], avoid: Iterable[str | None] = (), day_hours: float = 12, max_chars: int = 32
) -> tuple[list[str], str | None]:
    """(lugares únicos en orden, hora o franja) de las fotos de una página.

    `photos`: [{"taken_at": iso, "geo": {landmark, area…} | None}] en orden de lectura.
    No repite el nombre de la escena ni del capítulo (`avoid`): ya lo dice la cabecera.
    """
    skip = {fold_label(a) for a in avoid if a}
    places: list[str] = []
    for p in photos:
        name = photo_place(p.get("geo"), max_chars)
        if name and fold_label(name) not in skip and fold_label(name) not in {fold_label(x) for x in places}:
            places.append(name)
    times = [_dt(p["taken_at"]) for p in photos if p.get("taken_at")]
    return places, time_span(times, day_hours)


def trip_days(trip: dict) -> int | None:
    """Días del viaje contados como los lee quien ve las fechas: del primero al último, ambos
    incluidos («11–17 de marzo» = 7 días). `trip["days"]` de story.json cuenta solo los días
    con fotos (uno menos si alguno queda sin ninguna) y, junto a las fechas en el colofón,
    parecería una errata. Sin fechas, se usa ese valor."""
    if trip.get("start") and trip.get("end"):
        a, b = sorted((_dt(trip["start"]), _dt(trip["end"])))
        return (b.date() - a.date()).days + 1
    return int(trip["days"]) if trip.get("days") else None


def summary_line(trip: dict) -> str:
    """«7 días · 4 destinos · 412 km». Un solo destino no se cuenta; menos de 1 km, tampoco."""
    parts = []
    if days := trip_days(trip):
        parts.append(_plural(days, "día", "días"))
    n_dest = len(trip.get("route") or [])
    if n_dest > 1:
        parts.append(_plural(n_dest, "destino", "destinos"))
    if (trip.get("km") or 0) >= 1:
        parts.append(fmt_km(float(trip["km"])))
    return SEP.join(parts)


def trip_dates(trip: dict, year: bool = True) -> str | None:
    if trip.get("dates_custom"):  # escritas por el usuario: tal cual
        return trip.get("dates")
    if trip.get("start") and trip.get("end"):
        return date_span(trip["start"], trip["end"], year)
    return trip.get("dates")


def single_year(trip: dict) -> bool:
    return bool(trip.get("start") and trip.get("end") and _dt(trip["start"]).year == _dt(trip["end"]).year)


def colophon_lines(
    trip: dict,
    stats: dict | None = None,
    *,
    fonts: Iterable[str] = (),
    credits: Iterable[str],
) -> list[str]:
    """Líneas del colofón ('' = línea en blanco): nombre del viaje, fechas, ruta, cifras
    («7 días · 4 destinos · 412 km»), fotografías y, tras una línea en blanco, créditos.

    Cada dato en su línea: así se lee como una ficha y una columna estrecha no tiene que
    partir una frase a medias.
    `stats` (opcional): `photos` = fotos del álbum, `taken` = fotos del viaje (ficheros).
    `fonts`: familias usadas, para el crédito tipográfico (licencia SIL OFL). `credits`: los de los
    mapas, que exigen sus licencias.
    """
    stats = stats or {}
    lines = [trip.get("title") or ""]
    if d := trip_dates(trip):
        lines.append(d)
    route = [clean_place(r) for r in trip.get("route") or [] if clean_place(r)]
    if len(route) > 1:
        lines.append(SEP.join(route))
    lines.append(summary_line(trip))
    if stats.get("photos"):
        shots = _plural(int(stats["photos"]), "fotografía", "fotografías")
        if stats.get("taken") and stats["taken"] > stats["photos"]:
            shots += f" elegidas entre {fmt_number(int(stats['taken']))}"
        lines.append(shots)
    lines = [x for x in lines if x]
    tail = list(credits)
    fams = list(dict.fromkeys(f for f in fonts if f))
    if fams:
        joined = fams[0] if len(fams) == 1 else ", ".join(fams[:-1]) + " y " + fams[-1]
        tail.append(f"Tipografía: {joined} (SIL OFL)")
    return lines + ([""] + tail if tail else [])
