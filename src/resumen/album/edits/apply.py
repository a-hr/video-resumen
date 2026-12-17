"""Aplicar una operación al documento."""

from __future__ import annotations

from collections.abc import Callable

from resumen.core.errors import UserError

from .document import Edits, HeldSpread, Roles
from .operations import (
    MAX_TEXT,
    AddToSpread,
    ArrangeSpread,
    Include,
    LockSpread,
    Op,
    Relayout,
    Remove,
    Replace,
    Reset,
    SetCrop,
    SetFrames,
    SetPages,
    SetRole,
    SetStyle,
    SetTemplate,
    SetText,
)
from .snapshot import freeze, home_scenes, photo_elements, timestamps


class EditError(UserError):
    """Una edición que no se puede aplicar."""


BestLayout = Callable[[list[str]], HeldSpread | None]
"""Mejor maqueta de pliego para unas fotos (None si no caben juntas)."""


class _Book:
    """El libro manual mientras se edita: todo se lee y se escribe en el documento."""

    def __init__(self, ed: Edits, story: dict, best: BestLayout, roomy: int, same_shape: float):
        self.ed, self.best, self.roomy, self.same_shape = ed, best, roomy, same_shape
        self.chapter = {i: ci for i, (ci, _) in home_scenes(story).items() if ci is not None}
        self.ts = timestamps(story)
        self.aspect = {it["id"]: it.get("aspect") for it in story["items"]}

    # lectura
    def check(self, photo_id: str) -> None:
        if photo_id not in self.aspect:
            raise EditError(f"No existe la foto «{photo_id}» en este viaje")

    def spread(self, photo_id: str) -> HeldSpread | None:
        return next((h for h in self.ed.spreads if photo_id in h.ids), None)

    def role(self, photo_id: str) -> str | None:
        """cover | closer | hero | body, o None si no está en el álbum."""
        r = self.ed.roles
        if photo_id in (r.cover, r.closer):
            return "cover" if photo_id == r.cover else "closer"
        if photo_id in r.heroes:
            return "hero"
        return "body" if photo_id in (self.ed.selection or ()) else None

    def same_chapter(self, a: str, b: str) -> bool:
        return self.chapter.get(a) == self.chapter.get(b)

    # escritura
    def select(self, photo_id: str) -> None:
        if photo_id not in self.ed.selection:  # type: ignore[operator]
            self.ed.selection.append(photo_id)  # type: ignore[union-attr]

    def deselect(self, ids: set[str]) -> None:
        self.ed.selection = [i for i in self.ed.selection if i not in ids]  # type: ignore[union-attr]
        if not self.ed.selection:
            raise EditError("El álbum no puede quedarse sin ninguna foto")

    def drop_role(self, photo_id: str) -> None:
        r = self.ed.roles
        r.cover = None if r.cover == photo_id else r.cover
        r.closer = None if r.closer == photo_id else r.closer
        r.heroes = [h for h in r.heroes if h != photo_id]

    def set_role(self, role: str, photo_id: str) -> None:
        self.drop_role(photo_id)
        r = self.ed.roles
        if role == "hero":
            r.heroes = [h for h in r.heroes if not self.same_chapter(h, photo_id)] + [photo_id]
        else:
            setattr(r, role, photo_id)

    def change(self, held: HeldSpread, new: HeldSpread | None) -> None:
        """Cambia un pliego por otro con su mismo momento; None = sus fotos quedan sueltas."""
        k = next(k for k, h in enumerate(self.ed.spreads) if h is held)
        self.ed.spreads[k : k + 1] = (
            [] if new is None else [new.model_copy(update={"anchor": held.anchor, "pinned": held.pinned})]
        )

    def recompose(self, held: HeldSpread, ids: list[str]) -> None:
        self.change(held, self.best(ids) if ids else None)

    def take_out(self, photo_id: str) -> None:
        """Saca una foto de donde esté; el resto de su pliego sigue junto, recompuesto."""
        self.drop_role(photo_id)
        if (held := self.spread(photo_id)) is not None:
            self.recompose(held, [i for i in held.ids if i != photo_id])

    def swap(self, held: HeldSpread, mapping: dict[str, str], *, keep_layout: bool = False) -> None:
        """Cambia fotos de un pliego hueco a hueco; si alguna no tiene la forma de la anterior,
        se busca otra maqueta (salvo `keep_layout`)."""

        def alike(a: str, b: str) -> bool:
            x, y = self.aspect.get(a), self.aspect.get(b)
            return not x or not y or max(x / y, y / x) <= self.same_shape

        pages = [[mapping.get(i, i) for i in p] for p in held.pages]
        new = HeldSpread(templates=held.templates, pages=pages)
        if not keep_layout and not all(alike(a, b) for a, b in mapping.items() if a in held.ids):
            new = self.best(new.ids) or new
        self.change(held, new)

    def settle(self) -> None:
        """Coloca las fotos sueltas (añadidas, o que han dejado un papel) en el pliego de su
        capítulo más cercano en el tiempo. Si se llenaría demasiado, ese pliego se suelta y la
        maqueta reparte sus fotos, con un pliego más si hace falta."""
        r = self.ed.roles
        fixed = {r.cover, r.closer, *r.heroes} | {i for h in self.ed.spreads for i in h.ids}
        led = {self.chapter.get(h) for h in r.heroes}
        extra: dict[int, list[str]] = {}
        for i in sorted(
            (i for i in self.ed.selection if i not in fixed),  # type: ignore[union-attr]
            key=lambda i: (self.ts.get(i, 0.0), i),
        ):
            near = [
                (self.distance(i, h), len(h.ids), k)
                for k, h in enumerate(self.ed.spreads)
                if not h.pinned and self.same_chapter(h.ids[0], i)
            ]
            # Sin héroe, la apertura se llevará una de las sueltas: no se reparten aún
            if near and self.chapter.get(i) in led:
                extra.setdefault(min(near)[2], []).append(i)
        for held, ids in [(self.ed.spreads[k], ids) for k, ids in extra.items()]:
            every = [*held.ids, *ids]
            self.change(held, self.best(every) if len(every) <= self.roomy else None)

    def distance(self, photo_id: str, held: HeldSpread) -> float:
        t = self.ts.get(photo_id)
        when = [self.ts[i] for i in held.ids if i in self.ts]
        if t is None or not when:
            return 0.0
        return max(min(when) - t, t - max(when), 0.0)


def apply_op(
    ed: Edits,
    op: Op,  # type: ignore[valid-type]
    story: dict,
    album: dict,
    best: BestLayout,
    *,
    roomy: int = 7,
    same_shape: float = 1.25,
) -> Edits:
    """Documento nuevo con la operación aplicada (el original no se toca). Puede lanzar EditError.

    `roomy`: fotos con las que un pliego está lleno (a partir de ahí, al añadir se reparte);
    `same_shape`: cociente de aspectos hasta el que dos fotos valen para el mismo hueco.
    """
    ed = ed.model_copy(deep=True)
    if isinstance(op, Reset):
        if op.what == "all":
            return Edits(style=ed.style)
        ed.selection, ed.photos, ed.roles, ed.spreads, ed.pages = None, {}, Roles(), [], None
    elif isinstance(op, (SetPages, Relayout)):
        # Recolocar respeta las páginas que tiene el libro (pueden ser las que ha pedido el usuario)
        ed.pages = op.value if isinstance(op, SetPages) else album["pages"] if ed.selection is not None else None
        ed.spreads = [h for h in ed.spreads if h.pinned]
    elif isinstance(op, SetStyle):
        ed.style = op.value
    elif isinstance(op, SetText):
        _set_text(ed, op)
    else:
        book = _Book(ed, story, best, roomy, same_shape)
        if isinstance(op, (SetCrop, SetTemplate, SetFrames)):
            _set_look(book, op, story, album)
        else:
            # Cambia fotos o su sitio: el libro pasa a ser manual, tal como se ve
            freeze(ed, story, album)
            _arrange(book, op, album)
            book.settle()
    return ed


def _set_text(ed: Edits, op: SetText) -> None:
    value = None if op.value is None else " ".join(op.value.split())[:MAX_TEXT]
    if value is None or (not value and not op.key.startswith(("scene:", "caption:"))):
        ed.texts.pop(op.key, None)  # un título vacío no tiene sentido: vuelve el automático
    else:
        ed.texts[op.key] = value


def _set_look(book: _Book, op: SetCrop | SetTemplate | SetFrames, story: dict, album: dict) -> None:
    """Encuadre, maqueta o fotogramas de una foto que sigue en su sitio."""
    ed = book.ed
    book.check(op.id)
    if isinstance(op, SetCrop):
        where, value = ed.crops, op.crop
    elif isinstance(op, SetTemplate):
        where, value = ed.templates, op.template
    else:
        where, value = ed.frames, op.times
        ed.crops.pop(op.id, None)  # el encuadre era de la otra imagen
        # Un fotograma tiene menos resolución: sin congelar, la maqueta movería medio libro
        if value is not None and len(value) == 1:
            freeze(ed, story, album)
    if value is None:
        where.pop(op.id, None)
    else:
        where[op.id] = value  # type: ignore[assignment]


def _arrange(book: _Book, op: Op, album: dict) -> None:  # type: ignore[valid-type]
    if isinstance(op, (Include, Remove)):
        ids = op.ids if isinstance(op, Include) else [op.id]
        for i in ids:
            book.check(i)
        if isinstance(op, Include) and op.value:
            for i in ids:
                book.select(i)
        else:
            for i in ids:
                book.take_out(i)
            book.deselect(set(ids))
    elif isinstance(op, Replace):
        _replace(book, op.old, op.new)
    elif isinstance(op, SetRole):
        _set_role(book, op.role, op.id)
    else:
        held = _held_at(book, album, op.spread)
        if isinstance(op, LockSpread):
            held.pinned = op.value
        elif isinstance(op, ArrangeSpread):
            if sorted(op.layout.ids) != sorted(held.ids):
                raise EditError("El pliego ha cambiado: vuelve a abrir las maquetas")
            book.change(held, op.layout)
        elif isinstance(op, AddToSpread):
            _add(book, held, op.id)


def _held_at(book: _Book, album: dict, index: int) -> HeldSpread:
    s = next((s for s in album["spreads"] if s["index"] == index), None)
    els = photo_elements(s) if s and s["kind"] == "body" else []
    held = book.spread(els[0]["photo_id"]) if els else None
    if held is None:
        raise EditError("Ese pliego no se puede cambiar así")
    return held


def _replace(book: _Book, old: str, new: str) -> None:
    """`new` al sitio de `old`. Si ya estaba en el álbum, se intercambian; si no, `old` sale."""
    book.check(old)
    book.check(new)
    if old == new:
        return
    a, b = book.role(old), book.role(new)
    if a is None:
        raise EditError("Esa foto ya no está en el álbum")
    same = book.same_chapter(old, new)
    if a in ("body", "hero") and not same:
        raise EditError("Solo se puede cambiar por una foto del mismo capítulo: el álbum va en orden")
    at_old, at_new = book.spread(old), book.spread(new)
    if b is not None and same:  # intercambio
        if at_old is not None and at_old is at_new:
            book.swap(at_old, {old: new, new: old}, keep_layout=True)
            return
        book.drop_role(old)
        book.drop_role(new)
        for role, held, out, into in ((a, at_old, old, new), (b, at_new, new, old)):
            if held is not None:
                book.swap(held, {out: into})
            elif role != "body":
                book.set_role(role, into)
        return
    book.take_out(new)  # de otro capítulo: allí no cabe la vieja
    book.select(new)
    held = book.spread(old)
    book.drop_role(old)
    if held is not None:
        book.swap(held, {old: new})
    elif a != "body":
        book.set_role(a, new)
    if b is None:
        book.deselect({old})


def _set_role(book: _Book, role: str, photo_id: str) -> None:
    """Portada, cierre o apertura. La que había sigue en el álbum: vuelve a su capítulo."""
    book.check(photo_id)
    if photo_id not in book.chapter:
        raise EditError("Esa foto no tiene fecha o es de otro viaje: no se sabe a qué capítulo va")
    if book.role(photo_id) == role:
        return
    r = book.ed.roles
    old = {"cover": r.cover, "closer": r.closer}.get(role) or next(
        (h for h in r.heroes if role == "hero" and book.same_chapter(h, photo_id)), None
    )
    if old is not None and book.role(photo_id) is not None and book.same_chapter(old, photo_id):
        _replace(book, old, photo_id)
        return
    book.take_out(photo_id)
    book.select(photo_id)
    book.set_role(role, photo_id)


def _add(book: _Book, held: HeldSpread, photo_id: str) -> None:
    book.check(photo_id)
    if photo_id in held.ids:
        return
    if photo_id in book.chapter and not book.same_chapter(photo_id, held.ids[0]):
        raise EditError("Esa foto es de otro capítulo: el álbum va en orden")
    got = book.best([*held.ids, photo_id])
    if got is None:
        raise EditError("No caben más fotos en este pliego")
    book.take_out(photo_id)
    book.select(photo_id)
    book.change(held, got)
