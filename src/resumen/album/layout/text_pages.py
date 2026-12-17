"""Páginas y franjas de texto: título, aperturas, mapa general, pies y colofón."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from resumen.album.geometry.spec import BookSpec, Rect
from resumen.album.maps.coast import Land
from resumen.album.maps.defaults import DEFAULTS as MAP_DEFAULTS
from resumen.album.maps.element import map_element
from resumen.album.maps.stops import chapter_map_stops, destination_stop, labeled_places
from resumen.album.texts.content import (
    caption_parts,
    clean_place,
    colophon_lines,
    date_span,
    fold_label,
    roman,
    scene_label,
    single_year,
    summary_line,
    trip_dates,
)
from resumen.album.texts.defaults import SEP
from resumen.album.texts.typesetter import Align, Typesetter

from .text_stack import Piece, compose_text, element_id, outer_align, safe_box


def title_page(ts: Typesetter, spec: BookSpec, page: int, areas: dict[str, Rect], trip: dict) -> list[dict]:
    """Página de título: nombre del viaje, fechas y ruta («Venecia · Bolonia · Siena · Florencia»).

    Áreas: `title`, `dates`, `route` (las que haya; se tratan como una columna). Centrado.
    """
    g = ts.cfg["gaps_mm"]
    route = [clean_place(r) for r in trip.get("route") or [] if clean_place(r)]
    pieces = [
        Piece("title", "title", trip.get("title")),
        Piece("dates", "title_dates", trip_dates(trip), g["title_dates"]),
        Piece("route", "title_route", SEP.join(route) if len(route) > 1 else None, g["dates_route"], optional=True),
    ]
    return compose_text(ts, spec, page, pieces, areas, ("title", "dates", "route"), ts.cfg["valign"]["title"], "center")


def opening_text(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    areas: dict[str, Rect],
    chapter: dict,
    number: int | None,
    map_cfg: dict | None = None,
    *,
    trip: dict | None = None,
    city_dir: Path | None = None,
    log=lambda _: None,
) -> list[dict]:
    """Página de texto de la apertura de un capítulo.

    Número romano, nombre del destino (serif grande, ajustado al ancho), fechas (sin año si
    el viaje es de un solo año: ya lo dice la portada), región (+ excursiones) y el mapa del
    capítulo con sus escenas en el área `map`. Áreas: number, title, dates, places, map.
    Alineado a la izquierda: en la página izquierda es el lado exterior y abre la lectura.
    `number` = None para no numerar (viaje de un solo capítulo: un «I» solitario sobra). Si
    el capítulo no merece mapa (`has_chapter_map`), el área `map` queda vacía: conviene
    haber elegido la maqueta sin mapa. `city_dir`: carpeta donde dejar el plano de fondo.
    """
    g = ts.cfg["gaps_mm"]
    with_year = not (trip and single_year(trip))
    dates = (
        date_span(chapter["start"], chapter["end"], with_year)
        if chapter.get("start") and chapter.get("end")
        else chapter.get("dates")
    )
    places = [clean_place(chapter.get("region"))]
    places += [scene_label(sc) for sc in chapter.get("scenes") or [] if sc.get("kind") == "excursion"]
    places = list(dict.fromkeys(p for p in places if p and fold_label(p) != fold_label(chapter.get("name"))))
    pieces = [
        Piece("number", "chapter_number", roman(number) if number else None),
        Piece("title", "chapter_title", clean_place(chapter.get("name")), g["number_title"]),
        Piece("dates", "chapter_dates", dates, g["chapter_dates"]),
        Piece("places", "chapter_places", SEP.join(places) or None, g["dates_places"], optional=True),
    ]
    map_rect = safe_box(spec, page, areas.get("map"))
    out = compose_text(
        ts,
        spec,
        page,
        pieces,
        areas,
        ("number", "title", "dates", "places"),
        ts.cfg["valign"]["opening"],
        "left",
        [map_rect] if map_rect else [],
    )
    if map_rect:
        mcfg = {**MAP_DEFAULTS, **(map_cfg or {})}
        stops = chapter_map_stops(chapter, mcfg["min_stops"])
        if stops:
            out += _page_map(ts, spec, page, map_rect, stops, mcfg, "bottom", city_dir, log)
    return out


def _page_map(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    rect: Rect,
    stops: list[dict],
    mcfg: dict,
    edge: str,
    city_dir: Path | None,
    log,
    land: Land | None = None,
) -> list[dict]:
    """El mapa de una página, si queda algo que dibujar. La ruta entre destinos se une siempre; la de
    escenas va según `chapter_route`, con rótulos pequeños si son muchas y el plano detrás."""
    side, b = spec.side(page), spec.bleed
    scenes = not any(s.get("emphasis") for s in stops)
    el = map_element(
        ts,
        element_id(page, "map"),
        [page],
        spec.to_spread(rect, side),
        stops,
        mcfg,
        label_style="map_label_small" if scenes and len(stops) > mcfg["small_labels_from"] else "map_label",
        route=mcfg["chapter_route"] if scenes else True,
        land=land,
        page_box=spec.to_spread((-b, -b, spec.width + 2 * b, spec.height + 2 * b), side),
        city_dir=city_dir if scenes else None,
        panel=_map_panel(spec, page, rect, mcfg, edge),
        log=log,
    )
    return [el] if el["points"] else []


def _map_panel(spec: BookSpec, page: int, rect: Rect, mcfg: dict, edge: str) -> Rect:
    """Caja (pliego) del plano de la ciudad: la del mapa o, si va a sangre, de lado a lado de la
    página y hasta su borde de arriba o de abajo (`edge`); el texto queda en el papel."""
    x, y, w, h = rect
    if mcfg["city"].get("bleed"):
        b = spec.bleed
        x, w = -b, spec.width + 2 * b
        y, h = (-b, y + h + b) if edge == "top" else (y, spec.height + b - y)
    return spec.to_spread((x, y, w, h), spec.side(page))


def front_map_page(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    areas: dict[str, Rect],
    trip: dict,
    stops: list[dict],
    map_cfg: dict | None = None,
    land: Land | None = None,
    city_dir: Path | None = None,
    log=lambda _: None,
) -> list[dict]:
    """Página del mapa general (pliego de inicio): ruta del viaje + resumen («8 días · …»).

    `stops`: normalmente `trip_stops(story["chapters"])`. Áreas: map, summary.
    Si las paradas son escenas (viaje de un solo destino: ninguna destacada) se tratan como el
    mapa de un capítulo. Con menos de `min_stops` escenas con nombre (todas genéricas: un pueblo
    pequeño) el mapa serían puntos sin rótulo, que en papel parecen motas: se dibuja el
    destino, un punto con su nombre en el centro de la página (`destination_stop`).
    `land` (coast.Land): costa de fondo en toda la página, si el viaje es bastante grande.
    `city_dir`: si las paradas son escenas, carpeta donde dejar el plano de la ciudad de fondo.
    """
    out: list[dict] = []
    map_rect = safe_box(spec, page, areas.get("map"))
    mcfg = {**MAP_DEFAULTS, **(map_cfg or {})}
    if stops and not any(s.get("emphasis") for s in stops) and labeled_places(stops) < mcfg["min_stops"]:
        stops = destination_stop(trip, stops)
    if map_rect and stops:
        out += _page_map(ts, spec, page, map_rect, stops, mcfg, "top", city_dir, log, land)
    pieces = [Piece("summary", "summary", summary_line(trip))]
    out += compose_text(
        ts, spec, page, pieces, areas, ("summary",), ts.cfg["valign"]["front"], "center", [map_rect] if map_rect else []
    )
    return out


def colophon(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    areas: dict[str, Rect],
    trip: dict,
    stats: dict | None = None,
    credits: Iterable[str] = (),
) -> list[dict]:
    """Colofón de la última página (con la foto de cierre): el nombre del viaje en la serif
    cursiva de la ruta y, debajo, fechas, ruta, cifras y créditos (mapas, tipografías;
    `credits`: los que dependen de lo que lleve el libro).

    Pegado abajo en su área (su última línea se alinea con el pie de la foto o de la caja).
    Centrado bajo una foto ancha; en una columna estrecha junto a la foto, en bandera hacia
    el lado exterior (un bloque centrado y estrecho flota sin referencia).
    """
    used = {st["font"] for st in ts.styles.values()}
    fams = [ts.family(k) for k in ts.font_paths if k in used]
    head, *lines = colophon_lines(trip, stats, fonts=fams, credits=[*ts.cfg["credits"], *credits])
    pieces = [
        Piece("colophon-title", "title_route", head),
        Piece("colophon", "colophon", "\n".join(lines), ts.cfg["gaps_mm"]["colophon"], max_lines=2 * len(lines)),
    ]
    area = areas.get("colophon")
    content_w = spec.content_box(spec.side(page))[2]
    wide = area is not None and area[2] >= ts.cfg["colophon_center_min"] * content_w - 1e-6
    align: Align = "center" if wide else outer_align(spec, page)
    return compose_text(ts, spec, page, pieces, areas, ("colophon",), ts.cfg["valign"]["colophon"], align)


def scene_header(ts: Typesetter, spec: BookSpec, page: int, rect: Rect | None, name: str | None) -> dict | None:
    """Nombre de la escena que empieza en la página, en versalitas espaciadas en la cabecera.

    Alineado al **lado exterior** y pegado abajo (a las fotos que rotula). Exterior porque es
    lo que se ve al hojear, queda lejos del pliegue, coincide con el pie (que también va
    fuera) y hace el pliego simétrico: los rótulos enmarcan la doble página por fuera.
    En el interior saldría peor: junto al lomo el rótulo se hunde en la curva del papel y, en
    un pliego con escena a cada lado, los dos nombres se juntarían en el centro.
    La línea base cae siempre a la misma altura (la caja de línea apoyada en el borde
    inferior de la franja), con o sin tildes o colas («Á», «Q»): de página a página los
    rótulos no bailan. Solo si una tilde fuera a salirse por arriba se baja lo justo.
    """
    box = safe_box(spec, page, rect)
    if box is None or not name:
        return None
    b = ts.block(name, "scene", box[2], box[3])
    if b is None:
        return None
    y = max(box[1] + box[3] - b.height, box[1] - min(b.ink_top, 0.0))
    return ts.block_element(
        element_id(page, "scene"),
        [page],
        spec.to_spread((box[0], y, box[2], b.height), spec.side(page)),
        b,
        outer_align(spec, page),
    )


def footer_text(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    rect: Rect | None,
    photos: list[dict],
    *,
    avoid: Iterable[str | None] = (),
) -> str | None:
    """Texto automático del pie de una página: lugares de sus fotos + hora o franja.

    `photos`: [{"taken_at", "geo"}] de la página en orden de lectura; `avoid`: nombres que
    ya están a la vista (escena, capítulo). Ocupa como mucho `caption_max_width` de la
    franja: si no cabe se quitan lugares desde el final antes de reducir el cuerpo (que todos
    los pies tengan el mismo tamaño importa más que nombrarlos todos).
    """
    box = safe_box(spec, page, rect)
    if box is None:
        return None
    cfg = ts.cfg
    places, when = caption_parts(photos, avoid, cfg["caption_day_hours"], cfg["caption_max_place_chars"])
    places = places[: cfg["caption_max_places"]]
    st = ts.style("caption")
    size = ts.size("caption")
    cands = [SEP.join(places[:k] + ([when] if when else [])) for k in range(len(places), -1, -1)]
    cands = [c for c in cands if c]
    if not cands:
        return None
    room = box[2] * cfg["caption_max_width"]
    fits = [
        c
        for c in cands
        if ts.measure(ts.cased(c, "caption"), st["font"], size, st["weight"], st["tracking"])[0] <= room
    ]
    return fits[0] if fits else cands[-1]  # si ni la hora cabe, la más corta (se reducirá o partirá)


def caption_footer(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    rect: Rect | None,
    photos: list[dict],
    *,
    avoid: Iterable[str | None] = (),
    text: str | None = None,
) -> dict | None:
    """Pie discreto de la página, al lado exterior: el automático (`footer_text`) o, si se da,
    `text` (el del usuario). Solo en último caso se reduce o se parte en dos líneas. La caja de
    texto es la franja entera: el motor alinea fuera.
    """
    box = safe_box(spec, page, rect)
    text = text or footer_text(ts, spec, page, rect, photos, avoid=avoid)
    if box is None or not text:
        return None
    b = ts.block(text, "caption", box[2], box[3])
    if b is None:
        return None
    # Arriba de la franja (junto a las fotos), con el ascendente dentro; sin salirse por abajo.
    y = max(box[1], min(box[1] - b.top, box[1] + box[3] - b.height))
    return ts.block_element(
        element_id(page, "caption"),
        [page],
        spec.to_spread((box[0], y, box[2], b.height), spec.side(page)),
        b,
        outer_align(spec, page),
    )
