"""Estilos de texto y parámetros de composición, para usar las funciones sin config.yaml."""

from __future__ import annotations

SEP = " · "

# Palabras que no deben quedar al final de una línea («Ciudad / de Siena», no «Ciudad de / Siena»)
SHORT_WORDS = frozenset(  # (una lista daría una línea por palabra)
    "a al de del di da do dei della delle degli du e el en la las le les lo los o u un una y".split()  # noqa: SIM905
)

#: Estilos tipográficos (tamaños en pt para 300 mm; se escalan con el formato).
#: Claves: font (clave de style.fonts), weight (eje wght, solo fuentes variables),
#: size, case ("upper" | "none"), tracking (em), line_height (× size), color ("ink" |
#: "muted" | hex), min_ratio (tamaño mínimo al ajustar, × size), max_lines.
#: config.yaml: `album.style.sizes_pt` manda en los tamaños y `album.style.text.<estilo>`
#: puede cambiar cualquier otra clave.
STYLE_DEFAULTS: dict[str, dict] = {
    # Página de título
    "title": {"font": "serif", "weight": 500, "size": 54, "line_height": 1.05, "min_ratio": 0.55, "max_lines": 2},
    "title_dates": {"font": "sans", "size": 11, "case": "upper", "tracking": 0.18, "line_height": 1.3},
    "title_route": {
        "font": "serif_italic",
        "weight": 400,
        "size": 17,
        "line_height": 1.25,
        "color": "muted",
        "min_ratio": 0.75,
        "max_lines": 2,
    },
    # Apertura de capítulo
    "chapter_number": {
        "font": "sans",
        "size": 12,
        "case": "upper",
        "tracking": 0.1,
        "color": "muted",
        "min_ratio": 1.0,
    },
    "chapter_title": {
        "font": "serif",
        "weight": 500,
        "size": 46,
        "line_height": 1.05,
        "min_ratio": 0.6,
        "max_lines": 2,
    },
    "chapter_dates": {"font": "sans", "size": 10, "case": "upper", "tracking": 0.18, "line_height": 1.3},
    "chapter_places": {
        "font": "serif_italic",
        "weight": 400,
        "size": 15,
        "line_height": 1.25,
        "color": "muted",
        "min_ratio": 0.75,
        "max_lines": 3,
    },
    # Cuerpo. La cabecera es una sola línea en mayúsculas (sin descendentes): interlineado 1
    # para que quepa en la franja del margen superior también a 20×20 cm.
    "scene": {"font": "sans", "size": 7.5, "case": "upper", "tracking": 0.2, "line_height": 1.0, "min_ratio": 0.85},
    "caption": {"font": "sans", "size": 7, "tracking": 0.04, "color": "muted", "min_ratio": 0.9, "max_lines": 2},
    # Inicio y cierre
    "summary": {"font": "sans", "size": 9, "case": "upper", "tracking": 0.16, "line_height": 1.4, "max_lines": 2},
    "colophon": {"font": "sans", "size": 8.5, "tracking": 0.02, "line_height": 1.75, "color": "muted", "max_lines": 16},
    # Mapas (MapLabel no lleva tracking: estos estilos no deben usarlo). Los destinos del mapa
    # general van en la serif de los capítulos; las escenas, en la sans pequeña.
    "map_destination": {"font": "serif", "weight": 500, "size": 15, "min_ratio": 1.0},
    "map_label": {"font": "sans", "size": 8, "min_ratio": 1.0},
    "map_label_small": {"font": "sans", "size": 6.5, "color": "muted", "min_ratio": 1.0},
}
STYLE_BASE = {
    "weight": None,
    "case": "none",
    "tracking": 0.0,
    "line_height": 1.2,
    "color": "ink",
    "min_ratio": 0.8,
    "max_lines": 1,
}

#: Parámetros de composición: los de `album.texts` en config.yaml.
DEFAULTS: dict = {
    # Cuerpo mínimo legible al escalar a formatos pequeños: los pies de 7 pt a 20×20 cm
    # saldrían a 4,7 pt; se quedan en este mínimo (nunca por encima de su tamaño a 30×30).
    "min_legible_pt": 6.0,
    # Un texto que no cabe en una línea se reduce mientras conserve esta fracción del tamaño
    # que tendría partido en varias; si hay que reducir más, se parte en líneas equilibradas.
    "prefer_fewer_lines": 0.8,
    # Línea que acaba en palabra corta («de», «la», «di»…): cuenta como si midiera esto más
    # (y al menos la media). Se acepta hasta un 35 % de desequilibrio por partir con sentido:
    # «Torre / de Belém», «Museo de Arte / Antiga».
    "short_word_penalty": 0.35,
    # Espacios verticales (mm a 300 mm, se escalan): de la última línea base de un bloque a la
    # altura de las mayúsculas del siguiente. Así no dependen de las letras (acentos, «p», «y»).
    "gaps_mm": {
        "title_dates": 9.0,  # título del viaje → fechas
        "dates_route": 4.5,  # fechas → ruta
        "number_title": 5.5,  # número romano → nombre del capítulo
        "chapter_dates": 6.5,  # nombre del capítulo → fechas
        "dates_places": 3.5,  # fechas → región / lugares
        "colophon": 5.0,  # nombre del viaje → datos del colofón
    },
    # Posición vertical de cada pila de textos dentro de su columna. Las aperturas van arriba
    # para que el nombre de todos los capítulos caiga a la misma altura en el libro.
    "valign": {"title": "middle", "opening": "top", "front": "top", "colophon": "bottom"},
    "caption_max_places": 3,
    # Un pie es una nota al margen, no un titular: como mucho esta fracción del ancho de su
    # franja (si no cabe, fuera lugares desde el final; la hora se queda).
    "caption_max_width": 0.62,
    # Nombres más largos que esto suelen ser descripciones de GeoNames («Viewpoint over the Old
    # Town from the Cable Car»): en el pie se usa la zona en su lugar.
    "caption_max_place_chars": 32,
    "caption_day_hours": 12,  # franja mayor que esto y en días distintos: «5–6 may»
    # El colofón va centrado si su columna ocupa al menos esta fracción de la caja de contenido;
    # en una columna estrecha (junto a la foto de cierre) va en bandera hacia el lado exterior.
    "colophon_center_min": 0.5,
    # Escalas que prueba una pila de textos cuando no cabe en su columna
    "stack_shrink": [1.0, 0.92, 0.85, 0.78, 0.72, 0.66, 0.6],
    "credits": ["Mapas: GeoNames (CC BY 4.0)"],
}
