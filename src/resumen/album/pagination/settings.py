"""Parámetros de la paginación: los de `album.paginate` en config.yaml, para usar las funciones sueltas."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

INF = math.inf
EPS = 1e-9

DEFAULTS: dict[str, Any] = {
    # Búsqueda
    "max_photos_page": 6,  # fotos por página como mucho (maquetas de 1 a esta cantidad)
    "page_options": 3,  # K: maquetas distintas que se guardan por (ventana, nº de fotos, lado)
    "spread_options": 3,  # M: pliegos que se guardan por (inicio, fin, clase), de firmas distintas
    "max_drops": 3,  # reservas que una página puede saltarse entre sus fotos
    "max_gap": 2,  # fotos que se pueden saltar entre las dos páginas de un pliego
    "min_kept": 0.4,  # un hueco que dejaría ver menos de esto de la foto ni se calcula…
    "w_forbidden": 30.0,  # …y cuesta esto (solo se usa si no hay otra salida)
    "aspect_step": 0.02,  # huecos con aspectos a menos de esto (relativo) comparten recorte al evaluar
    # Por hueco
    "w_crop": 1.5,  # multiplica el coste del recorte de album.crop (pérdida, saliencia, caras)
    "w_face_cut": 5.0,  # además del coste del recorte, por cara cortada
    "w_face_fold": 3.0,  # y por cara en el pliegue
    "dpi_weight": 1.0,  # de dpi_target a dpi_min (cuadrático)
    "dpi_below_min": 20.0,  # por debajo de dpi_min, por cada 100 % que falte
    "prominence_lo": 0.05,  # área de página (fracción) de un hueco «pequeño» (prominencia 0)…
    "prominence_hi": 0.8,  # …y de uno a toda página (prominencia 1), en escala logarítmica
    "prominence_floor": 0.35,  # por debajo de esto (≈ hueco de 4,5×6 módulos), una floja no gana nada
    "w_strong_small": 1.0,  # foto que no va grande: w × valor × (1 − prominencia)
    "w_weak_big": 1.0,  # foto floja en hueco grande: w × (1 − valor) × (prominencia − suelo)
    "w_reserve": 0.1,  # por reserva colocada
    # Por página y pliego
    "w_scene_page": 2.0,  # cambio de escena dentro de una página
    "w_scene_spread": 0.4,  # cambio de escena entre las dos páginas de un pliego
    "w_label": 1.5,  # escena con rótulo que empieza en una página sin cabecera
    "w_split": 2.0,  # escena que cabe en un pliego, partida entre dos
    "w_split_big": 0.2,  # escena del doble de scene_fit o más, partida (rampa entre ambos)
    "scene_fit": 6,  # una escena con hasta estas elegidas «cabe en un pliego»
    "w_orphan": 0.6,  # el corte deja una sola foto de la escena a un lado
    "color_threshold": 16.0,  # ΔE (Lab) entre páginas enfrentadas que no cuesta…
    "color_range": 30.0,  # …y lo que hay que pasarse para el coste entero
    "w_color": 0.6,
    "w_bleed": 0.0,  # por foto a sangre (los estilos que las prefieren enteras lo suben)
    "balance_tolerance": 3,  # diferencia de nº de fotos entre las dos páginas que no cuesta
    "w_balance": 0.15,  # por foto de diferencia por encima
    "w_asymmetry": 0.6,  # dos páginas enfrentadas con las mismas fotos y maquetas distintas
    # sin contraste (ninguna o ambas a sangre): parece un descuido
    # Ritmo entre pliegos
    "airy_max": 2,  # pliego respirado: hasta estas fotos
    "dense_min": 6,  # denso: desde estas (medio, entre ambos)
    "w_rhythm": 0.5,  # misma clase que el pliego anterior
    "w_family": 0.25,  # por familia de maqueta repetida con el pliego anterior
    "boundary_class": "airy",  # clase de lo que rodea al cuerpo (apertura y cierre: respirados)
    # Saltos
    "w_skip": 3.0,  # elegida fuera: w_skip × (0,5 + valor); reserva: 0; fijada: imposible
}

CLASSES = ("none", "airy", "medium", "dense")
COMPONENTS = ("crop", "faces", "dpi", "prominence", "reserve", "forbidden", "bleed")


def boundary_index(c: Mapping[str, Any]) -> int:
    """Clase de densidad de lo que rodea al cuerpo del capítulo; 0 (ninguna) si no es una conocida."""
    return CLASSES.index(c["boundary_class"]) if c["boundary_class"] in CLASSES else 0


def config(cfg: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """DEFAULTS con lo que traiga `cfg` encima (la sección `album.paginate` de config.yaml)."""
    return {**DEFAULTS, **(cfg or {})}
