"""Pliegos de cuerpo: las fotos donde las puso la paginación, con sus rótulos y pies."""

from __future__ import annotations

from dataclasses import dataclass, field

from resumen.album import templates as T
from resumen.album.pagination.model import PagePlan, SpreadPlan

from .bodies import ChapterBody
from .book import Book
from .elements import editable_text
from .locks import paginate_body
from .text_pages import caption_footer, footer_text, scene_header


@dataclass
class _Chapter:
    """Lo que hace falta de un capítulo para rotular sus páginas."""

    doc: dict
    scene_of: dict[str, str]  # foto → id de escena
    fixed: set[frozenset[str]]  # fotos de cada pliego fijado a propósito
    headed: set[str] = field(default_factory=set)  # escenas cuyo nombre ya se ha visto en una cabecera

    @property
    def scenes(self) -> dict[str, dict]:
        return {sc["id"]: sc for sc in self.doc["scenes"]}


def body_spreads(book: Book, body: ChapterBody) -> None:
    """Pagina el cuerpo de un capítulo y añade sus pliegos."""
    if body.spreads <= 0 or not body.photos:
        book.skipped += [p.id for p in body.photos if p.must]
        return
    when = {p.id: p.ts for p in body.photos}
    plan, kept, overflow = paginate_body(
        body.photos, body.spreads, book.page, book.spec, book.crops, book.inp.cfg["paginate"], body.locks, when
    )
    released = body.asked_locks - sum(lk.pinned for lk in kept)
    lost = [p.id for p in body.photos if p.pinned and p.id in set(plan.skipped)] if overflow else None
    book.warnings += _warnings(body.doc["name"], released, lost)
    book.skipped += plan.skipped
    book.reserves_used += plan.reserves_used
    chapter = _Chapter(
        doc=body.doc,
        scene_of={p.id: p.scene for p in body.photos},
        fixed={frozenset(lk.ids) for lk in kept if lk.pinned},
    )
    for sp in plan.spreads:
        _add_spread(book, chapter, sp)


def _warnings(name: str, released: int, lost: list[str] | None) -> list[str]:
    out = []
    if released > 0:
        what = "Se ha soltado 1 pliego fijado" if released == 1 else f"Se han soltado {released} pliegos fijados"
        out.append(f"{what} de «{name}» para que quepan todas sus fotos")
    if lost is not None:
        what = "1 foto fijada no cabe" if len(lost) == 1 else f"{len(lost)} fotos fijadas no caben"
        out.append(f"{what} en los pliegos de «{name}»: {id_list(lost)}")
    return out


def id_list(ids: list[str], limit: int = 12) -> str:
    return ", ".join(ids[:limit]) + ("…" if len(ids) > limit else "")


def _add_spread(book: Book, chapter: _Chapter, sp: SpreadPlan) -> None:
    placements = [pl for pp in sp.page_plans for pl in pp.placements]
    elements = [book.photos.body_photo(pl, chapter.scene_of[pl.photo]) for pl in placements]
    texts: list[dict] = []
    # Maqueta de pliego: un solo pie para todo el pliego, en la página que diga la maqueta
    foot_side = T.resolve(book.photos.cat[sp.template], book.spec, "spread").footer_side if sp.template else None
    for pp in sp.page_plans:
        parts = [_header(book, chapter, pp)]
        if not sp.template:
            parts.append(_caption(book, chapter, pp, [pl.photo for pl in _reading_order(pp.placements)]))
        elif pp.side == foot_side:
            parts.append(_caption(book, chapter, pp, [pl.photo for pl in _reading_order(placements)]))
        for element, text in parts:
            elements += [element] if element else []
            texts += [text] if text else []
    book.add(
        "body",
        sp.pages,
        [sp.template] if sp.template else [pp.template for pp in sp.page_plans],
        elements,
        chapter=chapter.doc["id"],
        scenes=list(dict.fromkeys(chapter.scene_of[pl.photo] for pl in placements)),
        cost=sp.cost,
        detail=sp.cost_detail,
        texts=texts,
        locked=frozenset(pl.photo for pl in placements) in chapter.fixed,
    )


def _reading_order(placements: list) -> list:
    return sorted(placements, key=lambda pl: (pl.rect[1], pl.rect[0]))


def _header(book: Book, chapter: _Chapter, pp: PagePlan) -> tuple[dict | None, dict | None]:
    """(rótulo de la escena que empieza en la página, su texto editable)."""
    if not pp.header or not chapter.doc.get("show_scenes"):
        return None, None
    scenes = chapter.scenes
    named = next((s for s in pp.scene_starts if s in scenes and not scenes[s].get("generic")), None)
    # Una escena sin nombre también se ofrece: es la forma de ponérselo (o de devolvérselo)
    scene = named or next((s for s in pp.scene_starts if s in scenes), None)
    if not scene:
        return None, None
    sc = scenes[scene]
    element = scene_header(book.ts, book.spec, pp.page, pp.header, sc["name"]) if named else None
    if element:
        chapter.headed.add(scene)
    key = f"scene:{(sc.get('members') or sc['selected'])[0]}"
    return element, editable_text(key, "scene", pp.page, sc["name"] if named else "", sc.get("auto_name"))


def _caption(book: Book, chapter: _Chapter, pp: PagePlan, ids: list[str]) -> tuple[dict | None, dict | None]:
    """(pie de la página, su texto editable) para las fotos `ids`, en orden de lectura."""
    if book.inp.cfg["style"].get("captions", "page") != "page" or not pp.footer or not ids:
        return None, None
    ts, spec, own_texts = book.ts, book.spec, book.inp.edits.texts
    # No repetir lo que ya está a la vista: el destino y las escenas rotuladas. Una escena sin
    # cabecera no sale en ningún otro sitio: su nombre es justo lo que el pie debe decir.
    headed = [chapter.scene_of[i] for i in ids if chapter.scene_of[i] in chapter.headed]
    avoid = [chapter.doc["name"], *(chapter.scenes[s]["name"] for s in headed)]
    shots = book.photos.caption_photos(ids)
    auto = footer_text(ts, spec, pp.page, pp.footer, shots, avoid=avoid) or ""
    key = next((k for i in ids if (k := f"caption:{i}") in own_texts), None)
    own = own_texts[key] if key else None
    element = None if own == "" else caption_footer(ts, spec, pp.page, pp.footer, shots, avoid=avoid, text=own)
    return element, editable_text(key or f"caption:{ids[0]}", "caption", pp.page, auto if own is None else own, auto)
