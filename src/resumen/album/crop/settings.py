"""Parámetros del recorte: los de `album.crop` en config.yaml, para usar las funciones sueltas."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

Band = tuple[float, float]

DEFAULTS: dict[str, float] = {
    # Caras importantes (las únicas que mandan en el recorte)
    "face_min_area": 0.0012,  # fracción del área de la foto (≈ 3,5 % del lado): menos es fondo
    "face_rel_area": 0.12,  # y al menos esta fracción del área de la mayor (≈ 35 % de su lado)
    "face_min_score": 0.0,  # confianza mínima del detector (YuNet ya filtra con 0,75 al analizar)
    "face_edge_gap": 0.01,  # una cara a menos de esto del borde de la foto (fracción del lado) lo toca…
    "face_edge_area": 0.006,  # …y entonces solo cuenta si su área llega a esto (≈ 8 % del lado)
    # Aire alrededor de cada cara, en fracción de su lado mayor. La caja de YuNet va de la frente
    # a la barbilla: el aire deseado arriba cubre el pelo y abajo cuello y hombros (cortar por el
    # cuello es el recorte torpe típico). El mínimo es uniforme y es el que cuenta como «cortada».
    "face_air": 0.3,  # deseado a los lados: si falta, coste suave (w_air)
    "face_air_top": 0.6,  # deseado por encima (pelo y algo de aire)
    "face_air_bottom": 0.8,  # deseado por debajo (cuello y arranque de los hombros)
    "face_air_min": 0.12,  # mínimo en todos los lados: por debajo cuenta como cortada (faces_cut, w_face)
    # Cuerpo bajo cada cara (coste suave w_body), hasta el borde de la foto
    "body_height": 10.0,  # en alturas de la caja de la cara (de cejas a barbilla): de barbilla a pies
    "body_width": 2.6,  # en anchuras de la cara: hombros
    # Búsqueda
    "max_zoom": 1.0,  # > 1 permite ventanas más pequeñas (p. ej. 1,15 para sacar caras del pliegue)
    "zoom_steps": 4,  # niveles de zoom entre 1 y max_zoom
    "search_step": 0.004,  # paso de las posiciones candidatas (fracción de la foto)
    # Composición
    "center_y": 0.4,  # sin nada que mande: posición vertical de la ventana (0 arriba, 0,5 centro)
    "face_y": 0.4,  # altura preferida del centro de las caras dentro del recorte
    # Pesos del coste (≥ 0)
    "w_loss": 1.0,  # por fracción de la foto que no se ve
    "w_sal": 1.0,  # por fracción de la saliencia que queda fuera
    "w_face": 10.0,  # por cara importante cortada (la mayor pesa 1; las demás √área relativa)
    "w_air": 0.5,  # por falta de aire deseado (0–1, media ponderada de las caras)
    "w_body": 0.3,  # por fracción del cuerpo fuera (0–1, media ponderada de las caras)
    "w_band": 5.0,  # por cara importante en el pliegue
    "w_comp": 0.05,  # sujeto (caras o saliencia) lejos de tercios/centro
    "w_center": 0.02,  # desempate: preferir la posición natural (centrada)
}
EPS = 1e-9


def config(cfg: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """DEFAULTS con lo que traiga `cfg` encima (la sección `album.crop` de config.yaml)."""
    return {**DEFAULTS, **(cfg or {})}
