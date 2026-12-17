"""Estructura narrativa del viaje → story.json: capítulos (destinos), escenas (barrios) y qué fotos van.

`candidates` (de qué fotos se parte) → `trip` (atípicas, tramos, nombres) → `roles` (portada, cierre,
aperturas y pliegos) → `chapters` (escenas y curación) → `document`. Lo demás (`structure`, `curate`,
`naming`, `manual`) es lógica pura: cada foto lleva `ts`, `taken_at` (ISO con zona) y, si se puede,
`gps` ({lat, lon}).
"""

from .pipeline import run_story

__all__ = ["run_story"]
