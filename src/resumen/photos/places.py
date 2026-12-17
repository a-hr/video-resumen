"""Título automático: lugar y fechas del viaje."""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from resumen.core.dates import format_dates
from resumen.core.text import fold_name


def auto_title(assets: list[dict], folder_name: str, aliases: dict[str, str]) -> tuple[str, str | None]:
    """(lugar, fechas) a partir del GPS (geocodificación offline) y el EXIF.

    Si la carpeta se llama como una ciudad o región de las fotos («Toscana», «Oporto»), se usa
    ese nombre: es como el usuario llama a su viaje. Si no, la ciudad mayoritaria o la región.
    """
    places = [a["place"] for a in assets if a.get("place")]
    title = folder_name
    known = {
        fold_name(n)
        for p in places
        for n in (p["city"], p["region"], aliases.get(p["city"], ""), aliases.get(p["region"], ""))
        if n
    }
    if places and fold_name(folder_name) not in known:
        city, n = Counter(p["city"] for p in places).most_common(1)[0]
        if n / len(places) >= 0.5:
            title = city
        else:
            title = Counter(p["region"] for p in places).most_common(1)[0][0] or city
    title = aliases.get(title, title)
    dates = [datetime.fromisoformat(a["taken_at"]) for a in assets if not a.get("undated")]
    return title, (format_dates(dates) if dates else None)
