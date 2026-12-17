"""Lo que comparten los tests de textos y mapas: la tipografía del álbum y un viaje inventado."""

from resumen.album.geometry.spec import spec_from_config
from resumen.album.texts.typesetter import Typesetter
from resumen.core.config import load_config

ALBUM = load_config()["album"]
STYLE = ALBUM["style"]
FORMATS = ["square30", "square20", "landscape_a4"]
# La app no los ofrece, pero ni textos ni maquetas dependen de que la página sea cuadrada
OTHER_FORMATS = {
    "landscape_a4": {"width_mm": 297, "height_mm": 210},
    "portrait_a4": {"width_mm": 210, "height_mm": 297},
}
CREDITS = ALBUM["texts"]["credits"]


def spec_for(fmt="square30", pages=40):
    return spec_from_config({**ALBUM, "formats": {**ALBUM["formats"], **OTHER_FORMATS}}, pages, fmt)


def typesetter(scale=1.0):
    return Typesetter(STYLE, scale, ALBUM["texts"])


TRIP = {
    "title": "Italia 2025",
    "dates": "3–9 de mayo de 2025",
    "days": 7,
    "km": 412.0,
    "route": ["Venecia", "Bolonia", "Siena", "Florencia"],
    "start": "2025-05-03T11:00:00+02:00",
    "end": "2025-05-09T13:00:00+02:00",
}


def scene(sid, name, lat, lon, kind="base", generic=False, n=10):
    return {
        "id": sid,
        "name": name,
        "kind": kind,
        "generic": generic,
        "center": {"lat": lat, "lon": lon},
        "n_candidates": n,
    }


FLORENCIA = {
    "id": "florencia",
    "name": "Florencia",
    "region": "Toscana",
    "dates": "6–9 de mayo de 2025",
    "start": "2025-05-06T17:00:00+02:00",
    "end": "2025-05-09T13:00:00+02:00",
    "center": {"lat": 43.77, "lon": 11.25},
    "n_candidates": 120,
    "scenes": [
        scene("4.1", "Santa Maria Novella", 43.774, 11.249, n=20),
        scene("4.2", "Galería Uffizi", 43.768, 11.255, n=25),
        scene("4.3", "Piazzale Michelangelo", 43.763, 11.265, n=30),
        scene("4.4", "Fiesole", 43.806, 11.293, n=15),
        scene("4.5", "Palacio Pitti", 43.765, 11.240, n=12),
    ],
}


SIENA = {
    "id": "siena",
    "name": "Siena",
    "region": "Toscana",
    "start": "2025-05-04T15:00:00+02:00",
    "end": "2025-05-06T11:00:00+02:00",
    "center": {"lat": 43.32, "lon": 11.33},
    "n_candidates": 40,
    "scenes": [
        scene("3.1", "Siena", 43.332, 11.340, generic=True),
        scene("3.2", "Piazza del Campo", 43.318, 11.332),
        scene("3.3", "Siena", 43.326, 11.329, generic=True),
    ],
}


def photo(t, landmark=None, area=None):
    return {"taken_at": f"2025-05-03T{t}:00+02:00", "geo": {"landmark": landmark, "area": area}}
