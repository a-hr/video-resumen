"""Catálogo de maquetas de página, de pliego y especiales."""

from __future__ import annotations

from resumen.album.geometry.spec import EDGES

from .model import Align, Fit, Grid, Role, Size, SlotDef, Template

ALL = frozenset(EDGES)


def _s(
    col: float,
    row: float,
    cs: float,
    rs: float,
    size: Size = "medium",
    *,
    bleed: frozenset[str] | set[str] = frozenset(),
    fit: Fit = "cover",
    align: Align = "center",
) -> SlotDef:
    return SlotDef((col, row, cs, rs), frozenset(bleed), fit, align, size)


def _body(id: str, family: str, *slots: SlotDef, header: bool = True, footer: bool = True) -> Template:
    return Template(id, "page", "body", tuple(slots), {}, header, footer, family)


def _spread(id: str, family: str, *slots: SlotDef, header: bool = True, footer: bool = True) -> Template:
    return Template(id, "spread", "body", tuple(slots), {}, header, footer, family)


def _special(
    id: str,
    role: Role,
    *slots: SlotDef,
    areas: dict[str, Grid] | None = None,
    header: bool = False,
    footer: bool = False,
    family: str = "",
) -> Template:
    return Template(id, "page", role, tuple(slots), dict(areas or {}), header, footer, family or role)


TEMPLATES: tuple[Template, ...] = (
    # ---- 1 foto -----------------------------------------------------------------------
    # Página entera a sangre: el gran golpe (cuadrado; una vertical 3:4 conserva el 75 %).
    _body("p1-bleed", "bleed", _s(0, 0, 12, 12, "hero", bleed=ALL), header=False, footer=False),
    # Vertical a sangre por arriba, abajo y fuera, con una columna blanca hacia el lomo (≈0,74).
    _body(
        "p1-bleed-outer",
        "bleed",
        _s(2.5, 0, 9.5, 12, "hero", bleed={"top", "bottom", "outer"}),
        header=False,
        footer=False,
    ),
    # Apaisada a sangre por arriba y los lados; debajo, aire para el pie (≈1,30).
    _body("p1-bleed-top", "bleed", _s(0, 0, 12, 10, "hero", bleed={"top", "inner", "outer"}), header=False),
    # Paspartú: la foto entera, lo más grande que quepa en la caja de contenido.
    _body("p1-mat", "mat", _s(0, 0, 12, 12, "large", fit="contain")),
    # Paspartú ancho: más pequeña y algo por encima del centro (respirada).
    _body("p1-mat-air", "mat", _s(1.5, 1, 9, 9, "large", fit="contain")),
    # Vertical grande (9×12 → 0,751) pegada al lado exterior, aire hacia el lomo.
    _body("p1-portrait", "single", _s(3, 0, 9, 12, "large")),
    # Apaisada grande (12×9 → 1,352) arriba, aire debajo.
    _body("p1-landscape", "single", _s(0, 0, 12, 9, "large")),
    # ---- 2 fotos ----------------------------------------------------------------------
    # Dos verticales 3:4 lado a lado, centradas en alto.
    _body("p2-portraits", "pair", _s(0, 2, 6, 8, "large"), _s(6, 2, 6, 8, "large")),
    # Dos verticales en escalera: la del lomo arriba, la exterior abajo.
    _body("p2-portraits-step", "step", _s(0, 0, 6, 8, "large"), _s(6, 4, 6, 8, "large")),
    # Vertical grande en el lomo + vertical mediana fuera, alineadas abajo (7,5×10 + 4,5×6, 5:3
    # de ancho: contraste claro sin que la pequeña sea un «sello»; con 9×12 + 3×4 lo era, 1:9).
    _body("p2-big-small", "bigsmall", _s(0, 1, 7.5, 10, "large"), _s(7.5, 5, 4.5, 6, "medium")),
    # Vertical + apaisada en una banda de la misma altura (4,5×6 → 0,746 y 7,5×6 → 1,27),
    # centrada: dos fotos de orientación distinta lado a lado. Alineadas arriba con el mismo
    # ancho, bajo la apaisada quedaba un hueco de 3,5 módulos que parecía una foto que falta.
    _body("p2-portrait-landscape", "mixed", _s(0, 3, 4.5, 6, "large"), _s(4.5, 3, 7.5, 6, "large")),
    # La misma con la apaisada en el lomo.
    _body("p2-landscape-portrait", "mixed", _s(0, 3, 7.5, 6, "large"), _s(7.5, 3, 4.5, 6, "large")),
    # Dos apaisadas 4:3 apiladas y centradas.
    _body("p2-landscapes", "stack", _s(2, 0, 8, 6, "large"), _s(2, 6, 8, 6, "large")),
    # Dos apaisadas 4:3 en escalera.
    _body("p2-landscapes-step", "step", _s(0, 0, 8, 6, "large"), _s(4, 6, 8, 6, "large")),
    # ---- 3 fotos ----------------------------------------------------------------------
    # Vertical grande en el lomo + dos verticales apiladas fuera (8×10,5 + 4×5,25: todas ≈0,76).
    # El bloque mide 10,5 módulos: centrado en alto (fila 0,75), no colgado arriba, que dejaba
    # módulo y medio vacío abajo frente a una página llena.
    _body(
        "p3-big-two", "bigcol", _s(0, 0.75, 8, 10.5, "large"), _s(8, 0.75, 4, 5.25, "small"), _s(8, 6, 4, 5.25, "small")
    ),
    # La misma con la grande fuera.
    _body(
        "p3-two-big", "bigcol", _s(0, 0.75, 4, 5.25, "small"), _s(0, 6, 4, 5.25, "small"), _s(4, 0.75, 8, 10.5, "large")
    ),
    # Tres verticales en fila (≈0,72).
    _body("p3-row", "row", _s(0, 3, 4, 5.5, "medium"), _s(4, 3, 4, 5.5, "medium"), _s(8, 3, 4, 5.5, "medium")),
    # Vertical 3:4 + dos apaisadas 3:2 apiladas a su altura.
    _body("p3-portrait-two", "mixed", _s(0, 2, 6, 8, "large"), _s(6, 2, 6, 4, "medium"), _s(6, 6, 6, 4, "medium")),
    # Apaisada 4:3 arriba + dos verticales 2:3 debajo, en un bloque centrado de 8 columnas.
    _body("p3-landscape-two", "mixed", _s(2, 0, 8, 6, "large"), _s(2, 6, 4, 6, "medium"), _s(6, 6, 4, 6, "medium")),
    # Apaisada 3:2 a todo el ancho + dos 3:2 debajo.
    _body("p3-wide-two", "bigrow", _s(0, 0, 12, 8, "large"), _s(0, 8, 6, 4, "medium"), _s(6, 8, 6, 4, "medium")),
    # Tres tiras ≈2:1 apiladas (paisajes, panorámicas cortas).
    _body("p3-strips", "strips", _s(2, 0, 8, 4, "medium"), _s(2, 4, 8, 4, "medium"), _s(2, 8, 8, 4, "medium")),
    # ---- 4 fotos ----------------------------------------------------------------------
    # 2×2 verticales 3:4 (4,5×6 → 0,746), centradas.
    _body(
        "p4-grid-portraits",
        "grid",
        _s(1.5, 0, 4.5, 6, "medium"),
        _s(6, 0, 4.5, 6, "medium"),
        _s(1.5, 6, 4.5, 6, "medium"),
        _s(6, 6, 4.5, 6, "medium"),
    ),
    # 2×2 apaisadas 4:3 (6×4,5 → 1,362), centradas.
    _body(
        "p4-grid-landscapes",
        "grid",
        _s(0, 1.5, 6, 4.5, "medium"),
        _s(6, 1.5, 6, 4.5, "medium"),
        _s(0, 6, 6, 4.5, "medium"),
        _s(6, 6, 6, 4.5, "medium"),
    ),
    # Vertical grande + tres verticales en columna (9×12 + 3×4: todas ≈0,75).
    _body(
        "p4-big-three",
        "bigcol",
        _s(0, 0, 9, 12, "large"),
        _s(9, 0, 3, 4, "small"),
        _s(9, 4, 3, 4, "small"),
        _s(9, 8, 3, 4, "small"),
    ),
    # Apaisada 3:2 a todo el ancho + tres cuadradas.
    _body(
        "p4-wide-three",
        "bigrow",
        _s(0, 0, 12, 8, "large"),
        _s(0, 8, 4, 4, "small"),
        _s(4, 8, 4, 4, "small"),
        _s(8, 8, 4, 4, "small"),
    ),
    # Molinete: vertical + apaisada en cada columna, cruzadas.
    _body(
        "p4-pinwheel",
        "mixed",
        _s(0, 0, 6, 8, "large"),
        _s(6, 0, 6, 4, "medium"),
        _s(0, 8, 6, 4, "medium"),
        _s(6, 4, 6, 8, "large"),
    ),
    # Cuatro verticales en fila (3×4 → 0,741): una tira de contactos, también para secuencias.
    _body(
        "p4-row",
        "row",
        _s(0, 4, 3, 4, "small"),
        _s(3, 4, 3, 4, "small"),
        _s(6, 4, 3, 4, "small"),
        _s(9, 4, 3, 4, "small"),
    ),
    # ---- 5 fotos ----------------------------------------------------------------------
    # Vertical grande en el lomo + 2×2 verticales pequeñas fuera (6×8 + 3×4).
    _body(
        "p5-big-four",
        "bigblock",
        _s(0, 2, 6, 8, "large"),
        _s(6, 2, 3, 4, "small"),
        _s(9, 2, 3, 4, "small"),
        _s(6, 6, 3, 4, "small"),
        _s(9, 6, 3, 4, "small"),
    ),
    # La misma con la grande fuera.
    _body(
        "p5-four-big",
        "bigblock",
        _s(0, 2, 3, 4, "small"),
        _s(3, 2, 3, 4, "small"),
        _s(0, 6, 3, 4, "small"),
        _s(3, 6, 3, 4, "small"),
        _s(6, 2, 6, 8, "large"),
    ),
    # Tres verticales arriba + dos debajo, centradas (todas ≈0,72). Los bloques que no llenan
    # el alto van centrados en él: el blanco sobrante se reparte arriba y abajo y se lee como
    # margen, no como hueco.
    _body(
        "p5-rows",
        "rows",
        _s(0, 0.5, 4, 5.5, "medium"),
        _s(4, 0.5, 4, 5.5, "medium"),
        _s(8, 0.5, 4, 5.5, "medium"),
        _s(2, 6, 4, 5.5, "medium"),
        _s(6, 6, 4, 5.5, "medium"),
    ),
    # Tres verticales arriba + dos apaisadas 4:3 debajo (bloque de 10 módulos, centrado).
    _body(
        "p5-rows-mixed",
        "rows",
        _s(0, 1, 4, 5.5, "medium"),
        _s(4, 1, 4, 5.5, "medium"),
        _s(8, 1, 4, 5.5, "medium"),
        _s(0, 6.5, 6, 4.5, "medium"),
        _s(6, 6.5, 6, 4.5, "medium"),
    ),
    # Mosaico: cuadrada grande + dos cuadradas + dos 3:2 debajo.
    _body(
        "p5-mosaic",
        "mosaic",
        _s(0, 0, 8, 8, "large"),
        _s(8, 0, 4, 4, "small"),
        _s(8, 4, 4, 4, "small"),
        _s(0, 8, 6, 4, "medium"),
        _s(6, 8, 6, 4, "medium"),
    ),
    # ---- 6 fotos ----------------------------------------------------------------------
    # 3×2 verticales (≈0,72), centradas en alto.
    _body("p6-grid-portraits", "grid", *(_s(c, r, 4, 5.5, "medium") for r in (0.5, 6) for c in (0, 4, 8))),
    # 2×3 apaisadas 3:2 a toda la caja (densa).
    _body("p6-grid-landscapes", "grid", *(_s(c, r, 6, 4, "medium") for r in (0, 4, 8) for c in (0, 6))),
    # Dos verticales grandes + cuatro pequeñas en fila (6×8 + 3×4).
    _body(
        "p6-two-four",
        "bigrow",
        _s(0, 0, 6, 8, "large"),
        _s(6, 0, 6, 8, "large"),
        *(_s(c, 8, 3, 4, "small") for c in (0, 3, 6, 9)),
    ),
    # Mosaico: cuadrada grande + cinco cuadradas.
    _body(
        "p6-mosaic",
        "mosaic",
        _s(0, 0, 8, 8, "large"),
        _s(8, 0, 4, 4, "small"),
        _s(8, 4, 4, 4, "small"),
        *(_s(c, 8, 4, 4, "small") for c in (0, 4, 8)),
    ),
    # ---- pliegos ------------------------------------------------------------------------
    # Panorámica a doble página, a sangre (≈1,98).
    _spread(
        "s1-panorama-bleed",
        "panorama",
        _s(-12, 0, 24, 12, "hero", bleed={"top", "bottom", "outer"}),
        header=False,
        footer=False,
    ),
    # Panorámica con márgenes, centrada en alto (≈3,3: panorámicas del móvil).
    _spread("s1-panorama", "panorama", _s(-12, 2, 24, 8, "hero")),
    # Foto a sangre que cruza el lomo (≈1,48) + dos cuadradas en el exterior derecho.
    _spread(
        "s3-bleed-two",
        "panorama",
        _s(-12, 0, 18, 12, "hero", bleed={"top", "bottom", "outer"}),
        _s(6, 0, 6, 6, "medium"),
        _s(6, 6, 6, 6, "medium"),
    ),
    # ---- especiales ---------------------------------------------------------------------
    # Pág. 1: título del viaje, fechas y ruta.
    _special("title", "title", areas={"title": (0, 2.5, 12, 3), "dates": (0, 6, 12, 0.75), "route": (0, 7, 12, 1.5)}),
    # Pliego de inicio, izquierda: mapa de la ruta + resumen («7 días · 4 destinos · 412 km»).
    _special("front-map", "front_map", areas={"map": (0, 0, 12, 10.5), "summary": (0, 11, 12, 1)}),
    # Pliego de inicio, derecha: la portada a sangre o con paspartú.
    _special("front-photo-bleed", "front_photo", _s(0, 0, 12, 12, "hero", bleed=ALL)),
    _special("front-photo-mat", "front_photo", _s(0, 0, 12, 12, "large", fit="contain")),
    # Apertura de capítulo, izquierda: número, ciudad, fechas, lugares y mapa del capítulo.
    _special(
        "opening-text-map",
        "opening_text",
        areas={
            "number": (0, 0, 12, 0.75),
            "title": (0, 1, 12, 2.5),
            "dates": (0, 3.75, 12, 0.75),
            "places": (0, 4.75, 12, 1),
            "map": (0, 6.25, 12, 5.75),
        },
    ),
    # Sin mapa (capítulo de una sola escena): el bloque de texto algo por encima del centro.
    _special(
        "opening-text",
        "opening_text",
        areas={
            "number": (0, 3, 12, 0.75),
            "title": (0, 4, 12, 2.5),
            "dates": (0, 6.75, 12, 0.75),
            "places": (0, 7.75, 12, 1),
        },
    ),
    # Apertura de capítulo, derecha: el héroe a sangre, vertical a sangre o con paspartú.
    _special("opening-photo-bleed", "opening_photo", _s(0, 0, 12, 12, "hero", bleed=ALL)),
    _special(
        "opening-photo-bleed-outer", "opening_photo", _s(2.5, 0, 9.5, 12, "hero", bleed={"top", "bottom", "outer"})
    ),
    _special("opening-photo-mat", "opening_photo", _s(0, 0, 12, 12, "large", fit="contain")),
    # Última página: foto de cierre con paspartú arriba + colofón debajo…
    _special(
        "closing-top", "closing", _s(0, 0, 12, 8.5, "large", fit="contain"), areas={"colophon": (0, 9.5, 12, 2.5)}
    ),
    # …o la foto (vertical) hacia el lomo y el colofón abajo en el exterior.
    _special(
        "closing-side",
        "closing",
        _s(0, 0, 7.5, 10, "large", fit="contain", align="inner"),
        areas={"colophon": (8, 7, 4, 3)},
    ),
    # Sin foto de cierre: solo el colofón, abajo, en la misma posición que en closing-top.
    _special("closing-text", "closing", areas={"colophon": (0, 9.5, 12, 2.5)}),
)


def _index(templates: tuple[Template, ...]) -> dict[str, Template]:
    out: dict[str, Template] = {}
    for t in templates:
        if t.id in out:
            raise ValueError(f"Id de maqueta repetido: {t.id}")
        out[t.id] = t
    return out


_CATALOG = _index(TEMPLATES)


def catalog() -> dict[str, Template]:
    """Todas las maquetas por id (orden estable: el de definición)."""
    return dict(_CATALOG)


def body_templates(count: int | None = None) -> list[Template]:
    """Maquetas de página del cuerpo (opcionalmente, solo las de `count` fotos)."""
    return [t for t in TEMPLATES if t.kind == "page" and t.role == "body" and (count is None or t.count == count)]


def spread_templates(count: int | None = None) -> list[Template]:
    """Maquetas de pliego del cuerpo (panorámicas…)."""
    return [t for t in TEMPLATES if t.kind == "spread" and t.role == "body" and (count is None or t.count == count)]
