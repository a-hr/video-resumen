"""Todo lo precalculado para paginar un capítulo."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any

import numpy as np

from resumen.album.crop.cache import CropCache
from resumen.album.geometry.spec import BookSpec

from .candidates import Candidates, PhotoSelection, best_indices, evaluate_pages, selections
from .chapter import ChapterTable
from .costs import density_class
from .library import PreparedTemplate, locked_templates, share_matrix, template_library
from .model import Lock, PhotoIn
from .spreads import SpreadCandidates, spread_candidates


@dataclass
class ChapterContext:
    """Todo lo calculado sobre las fotos de un capítulo: candidatas de página y de pliego."""

    ch: ChapterTable
    tpls: list[PreparedTemplate]
    sels: dict[int, PhotoSelection]
    side_cands: dict[str, Candidates]
    sp_cands: Candidates
    spreads: SpreadCandidates
    share: np.ndarray
    locks: list[tuple[Lock, list[PreparedTemplate]]]


def _blocks(ch: ChapterTable, locks: list[Lock]) -> list[tuple[int, int]]:
    """Tramo [i, j) de las fotos de cada pliego fijado."""
    pos = {pid: k for k, pid in enumerate(ch.ids)}
    out = []
    for lk in locks:
        if any(i not in pos for i in lk.ids):
            raise ValueError("Un pliego fijado tiene fotos que no están en el capítulo")
        rows = sorted(pos[i] for i in lk.ids)
        if rows[-1] - rows[0] + 1 != len(rows):
            raise ValueError("Las fotos de un pliego fijado tienen que venir seguidas")
        out.append((rows[0], rows[-1] + 1))
    return out


def build_context(
    photos: list[PhotoIn], spec: BookSpec, crops: CropCache, c: Mapping[str, Any], locks: list[Lock] | None = None
) -> ChapterContext:
    locks = locks or []
    ch = ChapterTable(photos, spec, crops, c)
    library = template_library(spec, c)
    tpls = library[0] + library[1]
    families = sorted({tp.family for tp in tpls})
    fam_id, nfam = {f: k for k, f in enumerate(families)}, len(families)
    blocks = _blocks(ch, locks)
    sels = {k: _selections(ch, k, blocks) for k in sorted({tp.k for tp in tpls})}
    pages = {side: _candidates(ch, tpls, side, fam_id, sels) for side in ("left", "right", "spread")}
    wide = pages.pop("spread")

    codes: dict[str, int] = {}
    tpl_code = np.array([codes.setdefault(tp.template.id, len(codes)) for tp in tpls], dtype=np.int64)
    tpl_bleed = np.array([any(sd.bleed for sd in tp.template.slots) for tp in tpls], dtype=bool)
    spreads = spread_candidates(ch, pages["left"], pages["right"], wide, nfam, tpl_code, tpl_bleed)
    held = [(lk, _locked(lk, library)) for lk in locks]
    for m, ((a, b), (_, got)) in enumerate(zip(blocks, held)):
        sig = fam_id[got[0].family] * nfam + fam_id[got[-1].family]
        spreads = spreads.with_locked(a, b, int(density_class(np.array(b - a), c)), sig, m)
    return ChapterContext(ch, tpls, sels, pages, wide, spreads, share_matrix(nfam), held)


def _selections(ch: ChapterTable, k: int, blocks: list[tuple[int, int]]) -> PhotoSelection:
    """Selecciones de `k` fotos que no pisan un pliego fijado."""
    sel = selections(ch, k, int(ch.c["max_drops"]))
    ok = np.ones(len(sel.i), dtype=bool)
    for a, b in blocks:
        ok &= (sel.j <= a) | (sel.i >= b)
    return sel if ok.all() else PhotoSelection(*(getattr(sel, f.name)[ok] for f in fields(sel)))


def _candidates(
    ch: ChapterTable, tpls: list[PreparedTemplate], side: str, fam_id: dict[str, int], sels: dict[int, PhotoSelection]
) -> Candidates:
    """Las mejores de ese lado por ventana y nº de fotos.

    Diversas por maqueta, no por familia: si no, «p1-mat | p1-mat» no existiría porque p1-mat-air,
    de la misma familia, la desplaza en una de las dos páginas.
    """
    found = Candidates.concat(
        [
            evaluate_pages(ch, tp, ti, fam_id[tp.family], sels[tp.k])
            for ti, tp in enumerate(tpls)
            if tp.side == side and len(sels[tp.k].i)
        ]
    )
    return found.take(best_indices([found.i, found.j, found.k], found.tpl, found.cost, int(ch.c["page_options"])))


def _locked(lock: Lock, library: tuple[list[PreparedTemplate], list[PreparedTemplate]]) -> list[PreparedTemplate]:
    got = locked_templates(lock, library)
    if got is None or any(tp.k != len(p) for tp, p in zip(got, lock.pages)):
        raise ValueError("Un pliego fijado tiene una maqueta que no vale para sus fotos")
    return got
