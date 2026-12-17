"""Cuerpo de cada capítulo: quién abre, qué fotos lleva, qué pliegos conserva y cuántos le tocan."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from resumen.album.edits.document import HeldSpread
from resumen.album.geometry.spec import BookSpec
from resumen.album.pagination.library import lock_problem
from resumen.album.pagination.model import PhotoIn

from .balance import ChapterLoad, balance_spreads
from .inputs import BookInputs, LayoutError
from .locks import as_lock, fit_locks, loose_runs


@dataclass
class ChapterBody:
    doc: dict  # el capítulo de story.json
    hero: str | None  # la foto que lo abre
    photos: list[PhotoIn]  # las demás, en orden cronológico
    locks: list[HeldSpread] = field(default_factory=list)
    asked_locks: int = 0  # pliegos que el usuario fijó aquí a propósito
    spreads: int = 0  # pliegos de cuerpo (sin la apertura)


@dataclass
class Bodies:
    chapters: list[ChapterBody]
    left_out: list[str]  # fotos elegidas que se quedan fuera antes de paginar
    warnings: list[str]


def chapter_bodies(inp: BookInputs) -> Bodies:
    """Reparte las fotos de story.json: cada una, una sola vez en todo el libro."""
    seen = {i for i in (inp.story.get("cover"), inp.story.get("closer")) if i}
    left_out: list[str] = []
    bodies = [_chapter_body(inp, ch, seen, left_out) for ch in inp.story["chapters"]]
    # Un capítulo sin ninguna foto propia (todas hacen de portada o cierre) sería una apertura
    # frente a una página vacía: se omite (el mapa general sigue mostrando el destino).
    kept = [b for b in bodies if b.hero or b.photos]
    if not kept:
        raise LayoutError("Ningún capítulo tiene fotos propias: revisa story.json")
    empty = [b.doc["name"] for b in bodies if not b.hero and not b.photos]
    return Bodies(kept, left_out, [f"Capítulos sin fotos, fuera del álbum: {', '.join(empty)}"] if empty else [])


def _chapter_body(inp: BookInputs, ch: dict, seen: set[str], left_out: list[str]) -> ChapterBody:
    values = inp.values(ch)
    hero = _opener(inp, ch, values, seen)
    photos = []
    for sc in ch["scenes"]:
        for i, must in [(i, True) for i in sc["selected"]] + [(i, False) for i in sc["reserves"]]:
            if i in seen or i == hero or i not in inp.assets:
                continue
            seen.add(i)
            photos.append(inp.photo_in(i, values.get(i, 0.0), ch, sc, must=must, pinned=inp.pinned(i)))
    alone = len(photos) == 1 and photos[0].aspect < inp.cfg["layout"]["panorama_min_aspect"]
    if alone and photos[0].pinned and not inp.pinned(hero):
        # Una sola foto de cuerpo no llena un pliego y se quedaría fuera: si es fijada, abre
        # ella el capítulo y el héroe (no fijado) cede su sitio.
        if hero:
            left_out.append(hero)
        hero, photos = photos[0].id, []
    if hero:
        seen.add(hero)
    return ChapterBody(ch, hero, sorted(photos, key=lambda p: (p.ts, p.id)))


def _opener(inp: BookInputs, ch: dict, values: dict[str, float], seen: set[str]) -> str | None:
    """El héroe del capítulo; si no tiene, su mejor elegida (o su mejor reserva)."""
    if ch.get("hero") in inp.assets and ch.get("hero") not in seen:
        return ch["hero"]
    for key in ("selected", "reserves"):
        pool = [i for sc in ch["scenes"] for i in sc[key] if i not in seen and i in inp.assets]
        if pool:
            return max(pool, key=lambda i: (values.get(i, 0.0), i))
    return None


def keep_spreads(inp: BookInputs, bodies: list[ChapterBody], spec: BookSpec) -> list[str]:
    """Da a cada capítulo los pliegos que el usuario conserva: valen mientras todas sus fotos sigan
    en él. Devuelve los avisos de los fijados que se pierden."""
    warnings: list[str] = []
    homes = [{p.id for p in b.photos} for b in bodies]
    taken: set[str] = set()
    for held in inp.edits.spreads:
        ids = set(held.ids)
        home = next((b for b, own in zip(bodies, homes) if ids <= own), None)
        if home and not ids & taken and not lock_problem(as_lock(held), spec, inp.cfg["paginate"]):
            taken |= ids
            home.locks.append(held)
            home.asked_locks += held.pinned
        elif held.pinned:  # uno normal no se avisa: se recompone con las que queden
            warnings.append(
                "Un pliego fijado ha quedado libre: alguna de sus fotos ya no está en ese capítulo "
                f"({', '.join(held.ids[:4])}{'…' if len(held.ids) > 4 else ''})"
            )
    return warnings


def assign_spreads(inp: BookInputs, bodies: list[ChapterBody]) -> None:
    """Pliegos de cada cuerpo: el presupuesto de story.json, ajustado a lo que cada capítulo puede llenar."""
    per_page = int(inp.cfg["paginate"].get("max_photos_page", 6))
    loads = [_chapter_load(inp, b, per_page) for b in bodies]
    for b, n in zip(bodies, balance_spreads(loads, per_page)[0]):
        b.spreads = n


def _chapter_load(inp: BookInputs, b: ChapterBody, per_page: int) -> ChapterLoad:
    """Lo que hay que repartir en el capítulo. Suelta los pliegos conservados que no encajan."""
    pano_min = inp.cfg["layout"]["panorama_min_aspect"]
    when = {p.id: p.ts for p in b.photos}
    budget = int(b.doc["spreads"]) - 1  # story cuenta la apertura entre los pliegos del capítulo
    low, high = 0, None
    if b.locks:
        most = max(1, budget) if inp.edits.pages else None
        b.locks, low, high = fit_locks(b.photos, b.locks, when, pano_min, most, per_page)
    if inp.editing and b.locks:
        roomy = 2 * float(inp.cfg["pages"]["dense_photos_per_page"])
        budget = len(b.locks) + sum(math.ceil(len(run) / roomy) for run in loose_runs(b.photos, b.locks, when))
    held = {i for lk in b.locks for i in lk.ids}
    rest = [p for p in b.photos if p.id not in held]
    return ChapterLoad(
        must=sum(p.must for p in rest),
        reserves=sum(not p.must for p in rest),
        spreads=max(low, budget),
        panorama=len(rest) == 1 and rest[0].aspect >= pano_min,
        pinned=sum(p.pinned for p in rest),
        locked=len(b.locks),
        low=low,
        high=high,
    )
