"""Pliegos que no pagina el motor: título, inicio, aperturas de capítulo y cierre."""

from __future__ import annotations

from resumen.album.maps.coast import load_land
from resumen.album.maps.stops import has_chapter_map, trip_stops
from resumen.album.texts.content import trip_dates

from .bodies import ChapterBody
from .book import Book
from .elements import editable_text
from .text_pages import colophon, front_map_page, opening_text, title_page


def title_spread(book: Book) -> None:
    trip, page = book.inp.story["trip"], book.page
    book.add(
        "title",
        (None, page),
        [None, "title"],
        title_page(book.ts, book.spec, page, book.photos.areas("title", page), trip),
        texts=[
            editable_text("title", "title", page, trip["title"], trip.get("auto_title")),
            editable_text("dates", "dates", page, trip_dates(trip), trip_dates({**trip, "dates_custom": False})),
        ],
    )


def front_spread(book: Book) -> None:
    """Mapa general | portada."""
    story, page = book.inp.story, book.page
    elements = front_map_page(
        book.ts,
        book.spec,
        page,
        book.photos.areas("front-map", page),
        story["trip"],
        trip_stops(story["chapters"]),
        book.inp.cfg.get("maps"),
        load_land(),
        book.maps_dir,
        book.log,
    )
    template, cost, photo = _single(book, ["front-photo-bleed", "front-photo-mat"], story["cover"], page + 1, "cover")
    book.add("front", (page, page + 1), ["front-map", template], [*elements, photo], cost=cost)


def opening_spread(book: Book, body: ChapterBody, number: int | None) -> None:
    """Título y mapa del capítulo | su foto héroe."""
    ch, page, maps = body.doc, book.page, book.inp.cfg.get("maps")
    text_template = "opening-text-map" if book.multi and has_chapter_map(ch, maps) else "opening-text"
    elements = opening_text(
        book.ts,
        book.spec,
        page,
        book.photos.areas(text_template, page),
        ch,
        number,
        maps,
        trip=book.inp.story["trip"],
        city_dir=book.maps_dir,
        log=book.log,
    )
    template, cost = None, 0.0
    if body.hero:
        options = ["opening-photo-bleed", "opening-photo-bleed-outer", "opening-photo-mat"]
        template, cost, photo = _single(book, options, body.hero, page + 1, "hero")
        elements.append(photo)
    texts = []
    if first := next((i for sc in ch["scenes"] for i in sc.get("members") or sc["selected"]), None):
        texts = [editable_text(f"chapter:{first}", "chapter", page, ch["name"], ch.get("auto_name"))]
    book.add("opening", (page, page + 1), [text_template, template], elements, chapter=ch["id"], cost=cost, texts=texts)


def closing_spread(book: Book) -> None:
    """Última página: foto de cierre y colofón."""
    story, page = book.inp.story, book.page
    closer = story.get("closer")
    stats = {
        "photos": len({e["photo_id"] for e in book.placed()}) + bool(closer),
        "taken": story["stats"]["photos"],
    }
    has_city = any(e["type"] == "map" and e["base"] for s in book.spreads for e in s["elements"])
    credits = [book.inp.cfg["maps"]["city"]["credit"]] if has_city else []
    template, elements = "closing-text", []
    if closer:
        template, _, photo = _single(book, ["closing-top", "closing-side"], closer, page, "closer")
        elements.append(photo)
    areas = book.photos.areas(template, page)
    elements += colophon(book.ts, book.spec, page, areas, story["trip"], stats, credits)
    book.add("closing", (page, None), [template, None], elements)


def _single(book: Book, templates: list[str], photo_id: str, page: int, role: str) -> tuple[str, float, dict]:
    """La mejor de esas maquetas de una foto: (maqueta, coste, foto colocada)."""
    best = book.photos.single(templates, photo_id, page)
    scene = book.inp.items[photo_id].get("scene")
    return best.template, best.cost, book.photos.single_photo(best, photo_id, page, role, scene)
