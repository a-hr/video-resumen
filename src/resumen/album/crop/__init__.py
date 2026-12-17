"""Recorte inteligente de cada foto para su hueco de la maqueta y ppp efectivos (puro, testeado).

La paginación pregunta miles de veces «¿cómo queda esta foto en un hueco de aspecto a?». La
respuesta es una ventana normalizada (0–1) sobre la imagen orientada y un coste comparable
entre huecos, para que elija el mejor sitio de cada foto:

- La ventana es la **más grande** del aspecto del hueco (ancho o alto completo): en un álbum
  se pierde lo mínimo y se conservan los ppp. Solo se desplaza por el eje que sobra. El zoom
  extra existe (`max_zoom` > 1) pero viene apagado: ampliar baja los ppp y casi nunca mejora.
- Mandan las caras **importantes**: grandes en la foto y respecto a la mayor. Las diminutas
  del fondo no cuentan, ni las pequeñas que el propio encuadre ya corta (el turista que asoma
  por el borde); las grandes sí, aunque toquen el borde (la de quien sujeta el móvil).
- Cada cara importante debe quedar dentro con aire (∝ tamaño de la cara): un mínimo uniforme
  que, si falta, cuenta como cara cortada, y uno deseado (coste suave) que deja el pelo arriba
  y los hombros abajo, porque cortar por el cuello es el recorte torpe típico.
- Bajo cada cara hay un **cuerpo** (caja de hombros a pies, hasta el borde de la foto) que se
  intenta conservar con un coste suave: con la cara sola, a una persona de cuerpo entero en un
  hueco apaisado se le cortaban las piernas aunque cupiera entera.
- Si no caben todas se busca el recorte que menos daña, en este orden: mejor que falte aire
  que dejar fuera a alguien, y mejor dejarle fuera que partirle la cara por el borde, **salvo
  que no quede nadie**: una foto de gente sin ningunos ojos a la vista (dos torsos, o solo
  boca y barbilla) es peor que una cara partida por la frente. Si una cara no cabe, se
  conservan sus ojos.
- Sin caras se maximiza la saliencia conservada (rejilla 16×16 del residuo espectral, ver
  features.py) con un leve sesgo a que el sujeto caiga en un tercio o en el centro; sin
  saliencia, centrado (en vertical algo por encima del centro, como se encuadra a ojo).
- `band` es la franja x del **hueco** que cae en el pliegue del libro: ahí no puede quedar
  una cara (se perdería en el lomo); el resto de la foto puede pasar por el pliegue.
- `safe` es la parte del hueco donde una cara está a salvo del corte: en un hueco a sangre,
  el sangrado se guillotina y la zona segura del libro pide caras a más distancia del corte.
  Fuera de ella una cara cuenta como cortada (sin `safe`, todo el hueco vale).

Todas las posiciones candidatas se evalúan a la vez con numpy (≈0,3–0,4 ms por recorte en un M2
con datos reales; ≈0,8 ms con `max_zoom` > 1) y
`CropCache` memoriza por (foto, aspecto, franja, zona segura): la paginación repite mucho los
mismos huecos.
Determinista: candidatas ordenadas y desempate por la primera (la más arriba/izquierda).
"""

from .cache import CropCache, photo_inputs
from .faces import significant_faces
from .settings import DEFAULTS, config
from .solve import best_crop, full_frame
from .window import Crop, effective_dpi, refit

__all__ = [
    "Crop",
    "CropCache",
    "DEFAULTS",
    "best_crop",
    "config",
    "effective_dpi",
    "full_frame",
    "photo_inputs",
    "refit",
    "significant_faces",
]
