"""Meses y fechas en español."""

from __future__ import annotations

from datetime import datetime

MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
MONTHS_SHORT = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def format_dates(dates: list[datetime]) -> str:
    """Intervalo de fechas del viaje, sin repetir el mes ni el año si no cambian."""
    a, b = min(dates), max(dates)
    if a.date() == b.date():
        return f"{a.day} de {MONTHS[a.month - 1]} de {a.year}"
    if (a.year, a.month) == (b.year, b.month):
        return f"{a.day}–{b.day} de {MONTHS[a.month - 1]} de {a.year}"
    if a.year == b.year:
        return f"{a.day} de {MONTHS[a.month - 1]} – {b.day} de {MONTHS[b.month - 1]} de {a.year}"
    return f"{a.day} {MONTHS[a.month - 1][:3]} {a.year} – {b.day} {MONTHS[b.month - 1][:3]} {b.year}"
