"""Lo que dicen los textos del álbum: fechas, lugares, cifras y créditos."""

from datetime import datetime

import pytest
from support.book_text import CREDITS, TRIP, photo

from resumen.album.texts.content import (
    caption_parts,
    clean_place,
    colophon_lines,
    date_span,
    fmt_km,
    fmt_number,
    roman,
    scene_label,
    summary_line,
    time_span,
)


@pytest.mark.parametrize("n,r", [(1, "I"), (4, "IV"), (9, "IX"), (14, "XIV"), (40, "XL"), (1994, "MCMXCIV")])
def test_roman(n, r):
    assert roman(n) == r


def test_roman_out_of_range():
    with pytest.raises(ValueError):
        roman(0)


def test_numbers_and_km():
    assert fmt_km(9.4) == "9,4 km" and fmt_km(412.0) == "412 km" and fmt_km(1234) == "1234 km"
    assert fmt_number(12345) == "12 345"
    assert fmt_number(0.5, 1) == "0,5"


def test_date_span():
    assert date_span("2025-05-03T10:00", "2025-05-10T12:00") == "3–10 de mayo de 2025"
    assert date_span("2025-05-05T10:00", "2025-05-05T20:00", year=False) == "5 de mayo"
    assert date_span("2026-07-31T10:00", "2026-08-02T12:00", year=False) == "31 de julio – 2 de agosto"
    assert (
        date_span("2025-12-30T10:00", "2026-01-02T12:00", year=False) == "30 de diciembre de 2025 – 2 de enero de 2026"
    )


def test_time_span():
    assert time_span([datetime(2025, 5, 3, 17, 40), datetime(2025, 5, 3, 18, 5)]) == "17:40–18:05"
    assert time_span([datetime(2025, 5, 3, 17, 40, 5), datetime(2025, 5, 3, 17, 40, 40)]) == "17:40"
    assert time_span([datetime(2025, 5, 6, 17, 0), datetime(2025, 5, 7, 10, 30)]) == "6–7 may"
    assert time_span([datetime(2025, 5, 6, 23, 50), datetime(2025, 5, 7, 0, 30)]) == "23:50–00:30"  # misma noche
    assert time_span([]) is None


def caption(photos, avoid=()):
    places, when = caption_parts(photos, avoid)
    return " · ".join(places + ([when] if when else []))


def test_caption_places_and_times():
    photos = [
        photo("17:40", "Palazzo Contarini", "Isola della Giudecca"),
        photo("17:48", "Campo Santa Margherita", "Dorsoduro"),
        photo("17:55", "Palazzo Contarini", "Isola della Giudecca"),
        photo("18:05", None, "Dorsoduro"),
    ]
    assert caption(photos) == "Palazzo Contarini · Campo Santa Margherita · Dorsoduro · 17:40–18:05"
    # no repite el nombre de la escena; quita aclaraciones entre paréntesis
    photos = [photo("10:00", None, "Ribeira"), photo("10:30", "Piazza Grande (Via dell'Indipendenza)")]
    assert caption(photos, avoid=["ribeira"]) == "Piazza Grande · 10:00–10:30"
    # nombres-descripción de GeoNames: la zona en su lugar
    photos = [photo("12:20", "Viewpoint over the Old Town from the Cable Car", "Fontebranda")]
    assert caption(photos) == "Fontebranda · 12:20"
    # sin lugares ni horas
    assert caption([{"taken_at": None, "geo": None}]) == ""
    assert caption([photo("09:00")]) == "09:00"


def test_scene_label_and_clean_place():
    assert scene_label({"name": "Ribeira", "generic": False}) == "Ribeira"
    assert scene_label({"name": "Siena", "generic": True}) is None
    assert clean_place("  Castel  Nuovo (Maschio Angioino) ") == "Castel Nuovo"
    assert clean_place(None) is None


def test_summary_line():
    assert summary_line(TRIP) == "7 días · 4 destinos · 412 km"
    assert summary_line({"days": 1, "route": ["Siena"], "km": 6.3}) == "1 día · 6,3 km"
    assert summary_line({"days": 3, "route": ["Oporto"], "km": 0.4}) == "3 días"


def test_summary_days_match_dates():
    """Los días salen de las fechas que se imprimen, no de los días con fotos: del 11 al 17 son 7 días
    aunque uno no tenga ninguna y story.json cuente 6."""
    trip = {
        "days": 6,
        "route": ["Santander"],
        "km": 412.3,
        "start": "2025-03-11T17:00:00+01:00",
        "end": "2025-03-17T19:00:00+01:00",
    }
    assert date_span(trip["start"], trip["end"]) == "11–17 de marzo de 2025"
    assert summary_line(trip) == "7 días · 412 km"
    assert "7 días · 412 km" in colophon_lines(trip, credits=[])
    # Un solo día; y cruzando de mes
    assert summary_line({"start": "2025-05-06T10:00:00+02:00", "end": "2025-05-06T19:00:00+02:00"}) == "1 día"
    assert summary_line({"start": "2026-07-31T10:00:00+02:00", "end": "2026-08-02T09:00:00+02:00"}) == "3 días"


def test_dates_mix_photos_with_and_without_timezone():
    """Una cámara sin OffsetTimeOriginal da horas sin zona; junto a las del iPhone (con zona)
    ordenarlas lanzaba TypeError y tumbaba la maqueta. Se compara la hora de reloj de cada foto."""
    photos = [{"taken_at": "2025-05-03T16:00:00+02:00", "geo": None}, {"taken_at": "2025-05-03T17:55:00", "geo": None}]
    assert caption(photos) == "16:00–17:55"
    assert date_span("2025-05-03T16:00:00+02:00", "2025-05-06T10:00:00") == "3–6 de mayo de 2025"
    assert summary_line({"start": "2025-05-03T16:00:00+02:00", "end": "2025-05-06T10:00:00"}) == "4 días"
    # Entre zonas, la hora que se imprime es la del reloj de cada foto
    times = [datetime.fromisoformat("2025-05-03T09:00:00+02:00"), datetime.fromisoformat("2025-05-03T08:30:00+01:00")]
    assert time_span([t.replace(tzinfo=None) for t in times]) == "08:30–09:00"
    assert caption([{"taken_at": t.isoformat(), "geo": None} for t in times]) == "08:30–09:00"


def test_colophon_lines():
    lines = colophon_lines(
        TRIP, {"photos": 80, "taken": 640}, fonts=["Cormorant Garamond", "Montserrat"], credits=CREDITS
    )
    assert lines[0] == "Italia 2025"
    assert "3–9 de mayo de 2025" in lines
    assert "Venecia · Bolonia · Siena · Florencia" in lines
    assert "7 días · 4 destinos · 412 km" in lines  # cada dato en su línea
    assert "80 fotografías elegidas entre 640" in lines
    assert CREDITS[0] in lines
    assert "Tipografía: Cormorant Garamond y Montserrat (SIL OFL)" in lines
    assert "" in lines  # separa los créditos


def test_colophon_groups_big_numbers():
    lines = colophon_lines(TRIP, {"photos": 1204, "taken": 12345}, credits=[])
    assert "1204 fotografías elegidas entre 12\u00a0345" in lines  # 4 cifras: sin separar (RAE)
