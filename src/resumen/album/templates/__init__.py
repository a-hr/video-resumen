"""Biblioteca de maquetas del álbum: huecos sobre la retícula y su resolución a mm (puro, testeado).

Cada maqueta se define **una vez** en unidades de retícula (columna, fila, ancho y alto en
módulos; admite medios y cuartos de módulo) y se resuelve a milímetros con `BookSpec`. Como
`col` se cuenta desde el lomo, la misma definición sirve para la página derecha y, reflejada,
para la izquierda: un pliego con la misma maqueta a ambos lados sale simétrico.

Lo que da aspecto profesional es la coherencia, así que la biblioteca se ciñe a tres reglas:
- **Una sola medianil.** Dos fotos vecinas (cuyos lados se enfrentan) están a una medianil
  exacta o a más de un módulo (aire deliberado); nunca a «casi una medianil».
- **Todo en la retícula.** Cada borde cae en una línea de la retícula (o en el sangrado):
  las fotos de páginas distintas se alinean entre sí sin pensarlo.
- **Textos en su sitio.** Cabecera (nombre de escena) y pie siempre en la misma franja del
  margen superior/inferior, alineados con la caja de contenido y dentro de la zona segura.

Con un móvil, casi todas las fotos salen verticales 3:4 (el 91 % en un viaje real de 600), así
que hay huecos ≈0,75 para todas las cantidades de 1 a 6; además ≈1, ≈1,33, ≈1,5,
tiras ≈2 y panorámicas para casar los apaisados. Con la retícula de 30×30 (col 17,08 mm,
fila 16,92 mm, medianil 5 mm) salen, p. ej.: 6×8 módulos → 0,749; 9×12 → 0,751;
3×4 → 0,741; 8×6 → 1,357; 6×4,5 → 1,362; 12×8 → 1,527; 8×4 → 2,08.

Coordenadas (ver spec.py): una maqueta de **página** se resuelve en coordenadas de página;
una de **pliego** en coordenadas de pliego. En las de pliego `col` va con signo desde el
lomo: negativo en la página izquierda (−12 = borde exterior de su caja de contenido) y
positivo en la derecha; un hueco que cruza el 0 atraviesa el lomo sin medianil.
"""

from .definitions import ALL, body_templates, catalog, spread_templates
from .model import Resolved, Slot, SlotDef, Template
from .resolution import area_rect, band_of, fit_contain, resolve, slot_rect, text_band

__all__ = [
    "ALL",
    "Resolved",
    "Slot",
    "SlotDef",
    "Template",
    "area_rect",
    "band_of",
    "body_templates",
    "catalog",
    "fit_contain",
    "resolve",
    "slot_rect",
    "spread_templates",
    "text_band",
]
