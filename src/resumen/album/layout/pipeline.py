"""Monta el libro entero, pliego a pliego → album.json."""

from __future__ import annotations

from pathlib import Path

from resumen.album.geometry.spec import spec_from_config
from resumen.album.models import Album
from resumen.core.jsonio import write_json
from resumen.core.progress import Reporter

from .bodies import ChapterBody, assign_spreads, chapter_bodies, keep_spreads
from .body_spreads import body_spreads
from .book import Book, start_book
from .document import album_document
from .inputs import BookInputs, LayoutError, load_inputs
from .special_pages import closing_spread, front_spread, opening_spread, title_spread


def run_layout(folder: Path | str, rep: Reporter, fmt: str | None = None) -> dict:
    """story.json → album.json (y devuelve el documento)."""
    with rep.stage("Entradas de la maqueta"):
        inp = load_inputs(folder)
    if not inp.story["chapters"] or not inp.story.get("cover"):
        raise LayoutError("No hay fotos elegidas para el álbum: revisa story.json")
    found = chapter_bodies(inp)
    chapters, warnings = found.chapters, found.warnings
    budget = int(inp.story["budget"]["pages"])
    warnings += keep_spreads(inp, chapters, spec_from_config(inp.cfg, budget, fmt))
    assign_spreads(inp, chapters)

    has_front = int(inp.cfg["pages"].get("front_spreads", 1)) > 0
    pages = count_pages(chapters, has_front)
    removed = max(0, (budget - pages) // 2)
    warnings += _page_warnings(inp, pages, budget, removed)
    book = start_book(inp, spec_from_config(inp.cfg, pages, fmt), len(chapters) > 1, rep.info)
    book.warnings, book.skipped = warnings, found.left_out

    with rep.stage("Páginas especiales"):
        title_spread(book)
        if has_front:
            front_spread(book)
    with rep.stage("Paginación"):
        for k, body in enumerate(chapters, 1):
            opening_spread(book, body, k if book.multi else None)
            body_spreads(book, body)
    with rep.stage("Cierre"):
        assert book.page == book.spec.pages, (book.page, book.spec.pages)
        closing_spread(book)
    return _save(book, album_document(book, removed, dict(rep.timings)))


def count_pages(chapters: list[ChapterBody], has_front: bool) -> int:
    """Título + inicio + aperturas + cuerpos + cierre. Sale de la estructura y no del presupuesto: si
    story.json y la configuración no casan, el libro sigue siendo coherente."""
    return 2 + 2 * (has_front + len(chapters) + sum(b.spreads for b in chapters))


def _page_warnings(inp: BookInputs, pages: int, budget: int, removed: int) -> list[str]:
    out = []
    if removed and not inp.editing:
        what = "Se ha quitado 1 pliego" if removed == 1 else f"Se han quitado {removed} pliegos"
        out.append(f"{what}: no hay fotos para más ({pages} páginas en vez de {budget})")
    if pages < (least := int(inp.cfg["pages"]["min"])):
        out.append(f"El libro tiene {pages} páginas: muchas imprentas piden al menos {least}")
    return out


def _save(book: Book, doc: dict) -> dict:
    out = Album.model_validate(doc).model_dump(by_alias=True, mode="json")
    write_json(book.inp.cache / "album.json", out)
    return out
