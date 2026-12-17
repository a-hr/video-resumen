"""Qué fotos llevan un papel (portada, cierre, aperturas) y cuántos pliegos tiene cada capítulo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from resumen.photos.select.selection import pick_closer

from .candidates import Candidates
from .curate import chapter_spreads, page_budget, pick_hero, spreads_in
from .manual import manual_spreads
from .structure import items_of
from .trip import Trip


class Similarity:
    """Parecido CLIP entre fotos. Las del viaje, en una matriz: la curación lo pregunta miles de veces."""

    def __init__(self, cand: Candidates, trip: Trip):
        self._embeddings, self._index = cand.embeddings, cand.emb_index
        self._floor = cand.cfg["selection"].get("mmr_sim_floor", 0.7)
        self._at = {i: k for k, i in enumerate(trip.ids)}
        sub = self._embeddings[[self._index[i] for i in trip.ids]]
        self._matrix = sub @ sub.T

    def cosine(self, a: str, b: str) -> float:
        if a in self._at and b in self._at:
            return float(self._matrix[self._at[a], self._at[b]])
        return float(self._embeddings[self._index[a]] @ self._embeddings[self._index[b]])

    def rescaled(self, a: str, b: str) -> float:
        """Para MMR: 0 = claramente distintas."""
        return max(0.0, (self.cosine(a, b) - self._floor) / (1 - self._floor))


@dataclass(frozen=True)
class BookPlan:
    cover: str | None
    closer: str | None
    heroes: list[str | None]  # la foto que abre cada capítulo
    spreads: list[int]  # pliegos de cada capítulo, con su apertura
    density: float  # fotos por página a partir de las que un capítulo hecho a mano crece

    @property
    def roles(self) -> set[str]:
        return {i for i in (self.cover, self.closer) if i}


def weak_score(cand: Candidates, trip: Trip) -> float:
    """Por debajo de esta puntuación, una foto es floja para este viaje."""
    totals = sorted(it["total"] for it in trip.photos)
    return cand.cfg["selection"]["weak_score_ratio"] * (totals[len(totals) // 2] if totals else 0.0)


def plan_book(cand: Candidates, trip: Trip, div: Callable[[str, str], float]) -> BookPlan:
    cover, closer = _cover_and_closer(cand, trip, div)
    roles = {i for i in (cover, closer) if i}
    heroes = _heroes(cand, trip, roles)

    cfg = cand.pages_cfg
    counts = [len(items_of(ch)) for ch in trip.chapters]
    spreads = chapter_spreads(counts, spreads_in(page_budget(len(trip.photos), cfg)) - cfg["front_spreads"], cfg)
    # Con el nº de páginas puesto a mano, el libro solo crece si es que no caben
    density = cand.cfg["album"]["paginate"]["max_photos_page"] if cand.edits.pages else cfg["dense_photos_per_page"]
    if cand.manual is not None:
        bodies, locked = [], []
        for ch, hero in zip(trip.chapters, heroes):
            ids = {m["id"] for m in trip.bookable(items_of(ch))} - roles
            mine = [lk for lk in cand.edits.spreads if lk.ids and set(lk.ids) <= ids - {hero}]
            bodies.append(len(ids) - 1)  # sin el héroe; −1 = capítulo sin fotos
            locked.append((len(mine), sum(len(lk.ids) for lk in mine)))
        spreads = manual_spreads(spreads, bodies, locked, density)
    return BookPlan(cover, closer, heroes, spreads, density)


def _in_locked_spreads(cand: Candidates) -> set[str]:
    return {i for lk in cand.edits.spreads for i in lk.ids}


def _cover_and_closer(cand: Candidates, trip: Trip, div: Callable[[str, str], float]) -> tuple[str | None, str | None]:
    """Lo que pidió el usuario, si esa foto puede llevarlo; si no, la mejor para cada papel."""
    curation, selection, asked = cand.cfg["album"]["curation"], cand.cfg["selection"], cand.edits.roles
    photos = trip.bookable(range(len(trip.photos)))
    ids = {it["id"] for it in photos}
    # Lo que el usuario ya colocó (papeles y pliegos fijados) no se usa para cubrir un papel vacío
    reserved = _in_locked_spreads(cand) | {i for i in (asked.cover, asked.closer, *asked.heroes) if i}

    cover = asked.cover if asked.cover in ids else None
    cover = cover or pick_hero(photos, curation, exclude=reserved) or pick_hero(photos, curation)
    taken = {cover} if cover else set()
    if asked.closer in ids - taken:
        return cover, asked.closer
    if len(photos) < 3:
        return cover, None
    automatic = cand.manual is None
    closer = pick_closer(
        photos,
        selection["closer_min_prob"],
        selection["closer_last_fraction"],
        taken if automatic else taken | reserved,
        div,
        weak_score(cand, trip) if automatic else 0.0,
    )
    return cover, closer


def _heroes(cand: Candidates, trip: Trip, roles: set[str]) -> list[str | None]:
    curation, held = cand.cfg["album"]["curation"], _in_locked_spreads(cand)
    out = []
    for ch in trip.chapters:
        photos = trip.bookable(items_of(ch))
        ids = {it["id"] for it in photos} - roles
        asked = next((h for h in cand.edits.roles.heroes if h in ids), None)
        out.append(
            asked or pick_hero(photos, curation, exclude=roles | held) or pick_hero(photos, curation, exclude=roles)
        )
    return out
