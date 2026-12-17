"""Parámetros de los mapas: los de `album.maps` en config.yaml, para usar las funciones sueltas."""

from __future__ import annotations

# mm a 300 mm: se escalan con el formato. `city` viene apagado: con plano se descarga y se escribe
DEFAULTS: dict = {
    "margin_mm": 4.0,  # aire entre el dibujo (puntos) y el borde de la caja…
    "margin_frac": 0.08,  # … más esta fracción del lado menor (el dibujo no toca las esquinas)
    "min_span_km": 0.6,  # escala máxima: paradas a 100 m no se dibujan en extremos opuestos
    "same_place_km": 0.05,  # paradas más cerca que esto son el mismo punto
    "point_r_mm": 0.8,  # radio de un punto
    "emphasis_r_mm": 1.3,  # radio de un destino destacado
    "minor_r_mm": 0.5,  # radio de una parada sin nombre (escena genérica): se lee como de paso
    "line_gap_mm": 1.2,  # la ruta se corta a esto del borde de cada punto
    "curve": 0.1,  # combadura de cada tramo (flecha / longitud); 0 = rectas
    "curve_samples": 24,
    "label_gap_mm": 1.4,  # distancia del borde del punto a la etiqueta
    "label_pad_mm": 0.7,  # holgura mínima entre una etiqueta y otros puntos o etiquetas
    "label_clear_mm": 2.5,  # holgura deseable: más cerca de otro punto o etiqueta, se penaliza…
    "crowd_cost": 0.5,  # …con este coste por vecino (que no parezca que rotula a otro)
    "route_cost_mm": 0.5,  # coste por mm de ruta bajo una etiqueta (se evita, no se prohíbe)
    "shrink": [1.0, 0.86, 0.74, 0.62],  # escalas del dibujo a probar si no caben las etiquetas
    "emphasis_style": "map_destination",  # estilo de las etiquetas destacadas (destinos)
    "small_labels_from": 7,  # con más paradas que esto, el mapa de capítulo usa map_label_small
    "min_stops": 2,  # con menos lugares con nombre no se dibuja el mapa del capítulo
    # Mapa del capítulo: true = une sus escenas en orden; false = solo puntos; "auto" = une
    # solo si la ruta no se cruza consigo misma.
    "chapter_route": "auto",
    "stroke": "muted",  # color de la ruta (clave de style o hex)
    "fill": "ink",  # color de los puntos
    "stroke_mm": 0.35,
    "dash_mm": [1.2, 1.0],
    # Costa (Natural Earth): tierra en un tono suave por toda la página
    "coast": True,
    "coast_max_mm_per_km": 2.5,  # más ampliado que esto, sus ≈1 km de detalle se verían burdos
    "land_fill": "#f3f0ea",
    "land_stroke": "#d9d3c7",
    "land_stroke_mm": 0.15,
    "coast_detail_mm": 0.08,  # simplificación de la línea de costa
    "coast_min_area_mm2": 0.15,  # islas menores no se dibujan
    "coast_max_cover": 0.97,  # con más tierra que esto a la vista, no hay mar que enseñar
    "city_keep": 40,  # planos de ciudad guardados por carpeta
    "city_retry_s": 600,  # sin red: no reintentar la descarga en este rato
    # Plano de la ciudad detrás de la ruta en los mapas de escenas (`cityplan`)
    "city": {"enabled": False},
}
