"""Curación del álbum: presupuesto de páginas, reparto y elección por escena (lógica pura).

El álbum no elige «N fotos»: reparte pliegos entre capítulos según su volumen, fotos entre
escenas, y dentro de cada escena hace MMR con variedad de planos (general, gente, detalle).
Además de las elegidas, deja **reservas ordenadas** para que la maqueta pueda tomar más o
menos de cada escena según quepan.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

from resumen.photos.select.moments import allocate
from resumen.photos.select.selection import mmr_value

PEOPLE_SCENES = ("group", "selfie", "portrait")
DETAIL_SCENES = ("food", "detail")

Rule = Callable[[str, list[str]], bool]


def shot_type(scene: dict[str, float], faces: int, people: float, ccfg: dict) -> str:
    """Tipo de plano para dar variedad: «people», «detail» o «wide»."""
    posed = sum(scene.get(s, 0.0) for s in PEOPLE_SCENES)
    if (faces >= 1 and people >= ccfg["people_min_score"]) or posed >= ccfg["people_min_prob"]:
        return "people"
    if sum(scene.get(s, 0.0) for s in DETAIL_SCENES) >= ccfg["detail_min_prob"]:
        return "detail"
    return "wide"


# --- presupuesto -------------------------------------------------------------


def page_budget(n_candidates: int, pcfg: dict) -> int:
    """Páginas del interior: ≈ factor × √candidatas, entre min y max, par."""
    pages = pcfg["default"] if not pcfg["auto"] else round(pcfg["per_sqrt_candidate"] * math.sqrt(max(n_candidates, 1)))
    pages = max(pcfg["min"], min(pcfg["max"], pages))
    return pages + pages % 2


def spreads_in(pages: int) -> int:
    """Pliegos completos: la primera página (derecha) y la última (izquierda) van sueltas."""
    return max(0, (pages - 2) // 2)


def chapter_spreads(counts: list[int], available: int, pcfg: dict) -> list[int]:
    """Pliegos por capítulo ∝ candidatas^power, con mínimo de apertura + un pliego.

    Tope por capítulo: no más pliegos de los que llenaría a una foto por página.
    """
    if not counts:
        return []
    caps = [max(1, 1 + math.ceil((c - 1) / 2)) for c in counts]
    floor = pcfg["min_chapter_spreads"] if available >= len(counts) * pcfg["min_chapter_spreads"] else 1
    floors = [min(floor, cap) for cap in caps]
    return allocate(caps, max(available, sum(floors)), floors, pcfg["chapter_power"])


def chapter_photo_target(spreads: int, n_candidates: int, photos_per_page: float) -> int:
    """Fotos de un capítulo: el héroe de la apertura + las del resto de pliegos."""
    return min(n_candidates, 1 + round(max(0, spreads - 1) * 2 * photos_per_page))


# --- roles -------------------------------------------------------------------


def hero_value(it: dict, ccfg: dict) -> float | None:
    """Cuánto vale una foto para ir a sangre: escena amplia, pocas caras, resolución."""
    p = min(1.0, sum(it["scene"].get(s, 0.0) for s in ccfg["hero_scenes"]))
    if p < ccfg["hero_min_prob"]:
        return None
    w = ccfg["hero_weights"]
    return it["total"] * (1 - w["scene"] + w["scene"] * p) * (1 - w["people"] * it["people"]) * _sharp_enough(it, ccfg)


def _sharp_enough(it: dict, ccfg: dict) -> float:
    """1 con resolución de sobra para ir a sangre; baja con los píxeles que falten."""
    w = ccfg["hero_weights"]["resolution"]
    return 1 - w + w * min(1.0, it["megapixels"] / ccfg["hero_min_megapixels"])


def pick_hero(items: list[dict], ccfg: dict, exclude: set[str] = frozenset()) -> str | None:
    cands = [it for it in items if it["id"] not in exclude]
    if not cands:
        return None
    scored = [(hero_value(it, ccfg), it["id"]) for it in cands]
    themed = [(v, i) for v, i in scored if v is not None]
    if themed:
        return max(themed)[1]
    # sin paisajes: la más fuerte con buena resolución
    return max((it["total"] * _sharp_enough(it, ccfg), it["id"]) for it in cands)[1]


# --- elección por escena -----------------------------------------------------


def mmr_variety(
    cands: list[str],
    rel: dict[str, float],
    div: Callable[[str, str], float],
    shots: dict[str, str],
    k: int,
    lam: float,
    bonus: float,
    already: list[str],
    allowed: Rule | None = None,
    have: set[str] | None = None,
) -> list[str]:
    """MMR + bonificación a un tipo de plano que aún no tiene la escena (`have`)."""
    chosen: list[str] = []
    pool = list(cands)
    have = set(have or ())
    while pool and len(chosen) < k:
        ref = already + chosen
        ok = [c for c in pool if allowed is None or allowed(c, ref)]
        if not ok:
            break
        best = max(ok, key=lambda c: (mmr_value(c, rel, div, lam, ref) + (bonus if shots[c] not in have else 0.0), c))
        chosen.append(best)
        pool.remove(best)
        have.add(shots[best])
    return chosen


@dataclass
class ScenePick:
    chosen: list[str]  # en orden de elección: las mejores primero
    reserves: list[str]


@dataclass
class Curator:
    """Elige las fotos capítulo a capítulo, sin repetir lo que ya está en el álbum (`already`)."""

    score: dict[str, float]
    shots: dict[str, str]  # tipo de plano de cada foto
    sim: Callable[[str, str], float]  # coseno CLIP
    div: Callable[[str, str], float]  # el mismo, reescalado para MMR
    weak: float  # por debajo de esta puntuación, floja
    redundant: float  # coseno desde el que dos fotos son parecidas…
    near_dup: float  # …y casi idénticas
    cfg: dict  # album.curation
    pages_cfg: dict  # album.pages
    already: list[str]

    # Qué se admite junto a lo ya elegido, de menos a más exigente

    def distinct(self, c: str, ref: list[str]) -> bool:
        return all(self.sim(c, s) < self.redundant for s in ref)

    def decent(self, c: str, ref: list[str]) -> bool:
        """Ni floja ni casi idéntica a otra."""
        return self.score[c] >= self.weak and all(self.sim(c, s) < self.near_dup for s in ref)

    def strict(self, c: str, ref: list[str]) -> bool:
        return self.decent(c, ref) and self.distinct(c, ref)

    def by_hand(self, scenes: list[list[str]], wanted: set[str]) -> list[ScenePick]:
        """Exactamente las del usuario, las mejores primero; sin reservas."""
        return [ScenePick(sorted((i for i in s if i in wanted), key=lambda i: (-self.score[i], i)), []) for s in scenes]

    def chapter(
        self, scenes: list[list[str]], pinned: set[str], target: int, hero: str | None = None
    ) -> list[ScenePick]:
        """Las fotos de cada escena de un capítulo.

        `scenes`: candidatas de cada una (sin el héroe ni otros papeles). `target`: fotos del
        capítulo, contando el héroe.
        """
        self.already += [hero] if hero else []
        target = max(0, target - bool(hero))
        counts = [len(s) for s in scenes]
        floors = [sum(i in pinned for i in s) for s in scenes]
        quotas = allocate(counts, target, floors, self.pages_cfg["scene_power"]) if scenes else []
        chosen = [[i for i in s if i in pinned] for s in scenes]
        self.already += [i for c in chosen for i in c]

        for scene, got, quota in zip(scenes, chosen, quotas):
            self._fill(scene, got, quota)
        self._fill_gaps(scenes, chosen, min(target, sum(counts)))
        return [ScenePick(c, self._reserves(s, c)) for s, c in zip(scenes, chosen)]

    def _best(self, scene: list[str], chosen: list[str], k: int, allowed: Rule | None) -> list[str]:
        """Las `k` mejores de la escena que quedan por elegir (menos si no hay bastantes admitidas)."""
        rest = [i for i in scene if i not in chosen]
        have = {self.shots[i] for i in chosen}
        lam, bonus = self.cfg["mmr_lambda"], self.cfg["variety_bonus"]
        return mmr_variety(rest, self.score, self.div, self.shots, k, lam, bonus, self.already, allowed, have)

    def _take(self, chosen: list[str], ids: list[str]) -> None:
        chosen += ids
        self.already += ids

    def _fill(self, scene: list[str], chosen: list[str], quota: int) -> None:
        got = self._best(scene, chosen, max(0, quota - len(chosen)), self.strict)
        if not got and not chosen and quota > 0:  # mínimo una por escena, aunque se parezca
            tries = (self._best(scene, chosen, 1, allowed) for allowed in (self.decent, self.distinct, None))
            got = next(filter(None, tries), [])
        self._take(chosen, got)

    def _fill_gaps(self, scenes: list[list[str]], chosen: list[list[str]], target: int) -> None:
        """Huecos (escenas sin fotos distintas): la mejor de cualquier escena del capítulo."""
        for allowed in (self.strict, self.decent):
            while sum(map(len, chosen)) < target:
                best = [(i, k) for k, s in enumerate(scenes) for i in self._best(s, chosen[k], 1, allowed)]
                if not best:
                    break
                i, k = max(best, key=lambda b: (self._value(b[0]), b[0]))
                self._take(chosen[k], [i])

    def _value(self, photo_id: str) -> float:
        return mmr_value(photo_id, self.score, self.div, self.cfg["mmr_lambda"], self.already)

    def _reserves(self, scene: list[str], chosen: list[str]) -> list[str]:
        k = max(1, math.ceil(self.pages_cfg["reserve_ratio"] * len(chosen))) if scene else 0
        return self._best(scene, chosen, k, self.decent)
