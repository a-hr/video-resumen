"""Paginación de un capítulo: qué fotos van en cada página, con qué maqueta y en qué hueco
(programación dinámica exacta sobre la secuencia cronológica; puro, testeado).

Para un capítulo con B pliegos de cuerpo, la paginación decide a la vez cuántas fotos lleva
cada página, qué maqueta usa (o una de pliego: panorámica), qué foto va en cada hueco y con
qué recorte. Lo que hace que un álbum parezca de profesional no es una regla sino el
equilibrio entre muchas pequeñas, así que todo es un **coste** y se minimiza la suma:

- **Por hueco:** el coste del recorte (`crop.py`: lo que se pierde, caras cortadas o en el
  pliegue), los ppp por debajo del objetivo y la **prominencia**: una foto de valor alto en
  un hueco pequeño o una floja en uno grande. Así la mejor del grupo se lleva la página.
- **Por página:** un cambio de escena dentro de la página (alto: se mezclan dos lugares) y
  una escena con rótulo que empieza en una página sin sitio para su cabecera.
- **Por pliego:** cambio de escena entre sus dos páginas (medio; en el corte entre pliegos
  no cuesta nada: es donde el lector pasa página), una escena pequeña partida entre dos
  pliegos, armonía de color entre las páginas enfrentadas, dos páginas de densidad muy
  distinta, dos páginas con el mismo nº de fotos y maquetas casi iguales (o simetría o
  contraste: lo de en medio parece un descuido), y el **ritmo**: misma clase de densidad
  (respirado / medio / denso) o misma familia de maqueta que el pliego anterior.
- **Saltos:** una elegida se puede quedar fuera (caro, ∝ su valor); una reserva, gratis;
  una fijada, nunca. Colocar una reserva cuesta un poco: solo entran si mejoran el libro.

Estructura del cálculo (todo vectorizado con numpy; determinista, desempates por orden):
1. Tabla de costes foto × hueco para cada maqueta y lado. Los huecos idénticos (mismo
   aspecto, franja, zona segura y tamaño) son un solo «tipo»: la asignación foto→hueco se
   busca entre las permutaciones distintas de tipos (en 6 fotos iguales, una sola), exacta.
2. Candidatas de página: ventanas contiguas de la secuencia en las que van todas las
   elegidas y se pueden saltar reservas interiores; por (ventana, nº de fotos, lado) quedan
   las K mejores de maquetas distintas (de familias distintas se perdería, p. ej., la
   maqueta gemela de la otra página, que es la que da simetría).
3. Candidatas de pliego: pares izquierda + derecha (con hasta `max_gap` saltos entre ambas)
   y maquetas de pliego; por (inicio, fin, clase) quedan las M mejores de firmas distintas.
4. Programación dinámica sobre (fotos consumidas, pliegos hechos, clase del pliego anterior,
   si la última colocada es de la escena de la siguiente), con saltos entre pliegos: un corte
   solo parte una escena si a ambos lados hay fotos suyas colocadas (saltarse las reservas
   del principio de una escena no la parte). La repetición de familia se mide contra el
   pliego anterior del mejor camino a cada estado (aproximación determinista; el resto es
   exacto sobre las candidatas que quedan tras la poda).
5. Si no hay camino (más elegidas de las que caben y fijadas lejos unas de otras), se quitan
   de antemano las no fijadas más flojas, las mínimas que hagan falta, y se cobran como saltos.
"""

from .library import lock_problem
from .model import ChapterPlan, Lock, PagePlan, PhotoIn, Placement, SpreadPlan
from .settings import CLASSES, DEFAULTS, config
from .solve import alternatives, paginate

__all__ = [
    "CLASSES",
    "ChapterPlan",
    "DEFAULTS",
    "Lock",
    "PagePlan",
    "PhotoIn",
    "Placement",
    "SpreadPlan",
    "alternatives",
    "config",
    "lock_problem",
    "paginate",
]
