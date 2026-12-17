"""Etapa «layout» del álbum → .cache/<carpeta>/album.json (contrato `resumen.album/1`).

Toma story.json (capítulos, escenas, elegidas y reservas) y monta el libro pliego a pliego:
página de título, pliego de inicio (mapa general | portada), por capítulo un pliego de
apertura (título y mapa | foto héroe) y sus pliegos de cuerpo (paginación por programación
dinámica), y la página de cierre con el colofón. Todo determinista: mismas entradas, mismo libro.
"""

from .alternatives import spread_alternatives
from .inputs import LayoutError
from .pipeline import run_layout

__all__ = ["LayoutError", "run_layout", "spread_alternatives"]
