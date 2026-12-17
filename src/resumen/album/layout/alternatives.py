"""Otras maquetas para las fotos de un pliego."""

from __future__ import annotations

from pathlib import Path

from resumen.album.edits.document import Edits
from resumen.album.edits.snapshot import home_scenes
from resumen.album.geometry.spec import spec_from_config
from resumen.album.pagination.model import PhotoIn, SpreadPlan
from resumen.album.pagination.solve import alternatives

from .elements import Builder
from .inputs import BookInputs, load_inputs

NOWHERE: tuple[dict, dict] = ({"scenes": []}, {"id": "", "generic": True})  # (capítulo, escena)


def spread_alternatives(
    folder: Path | str, ids: list[str], limit: int | None = None, fmt: str | None = None, edits: Edits | None = None
) -> list[dict]:
    """Composiciones posibles de un pliego de cuerpo con exactamente esas fotos, la mejor primero.

    Cada una: {templates, pages (fotos por hueco), cost, photos: elementos ya colocados}. Lista
    vacía si esas fotos no caben en un pliego. Solo lee la caché; no escribe nada.
    """
    inp = load_inputs(folder, edits)
    ids = [i for i in dict.fromkeys(ids) if i in inp.assets and i in inp.items]
    if not ids:
        return []
    layout = inp.cfg["layout"]
    if len(ids) == 1 and inp.aspect(ids[0]) < layout["panorama_min_aspect"]:
        return []  # una sola foto no da para un pliego, salvo panorámica
    spec, crops = spec_from_config(inp.cfg, int(inp.story["budget"]["pages"]), fmt), inp.crops(ids)
    plans = alternatives(_photos(inp, ids), 2, spec, crops, inp.cfg["paginate"], limit or layout["alternatives"])
    builder = Builder(inp, spec, crops)
    return [_option(builder, sp) for sp in plans]


def _photos(inp: BookInputs, ids: list[str]) -> list[PhotoIn]:
    """Las fotos como las vería la paginación, en orden. También las descartadas tienen escena (la del
    rato en que se hicieron): sin ella acabarían solas en una página, como si fueran de otro sitio."""
    scenes = {sc["id"]: (ch, sc) for ch in inp.story["chapters"] for sc in ch["scenes"]}
    home = {i: scenes[sid] for i, (_, sid) in home_scenes(inp.story).items() if sid is not None}
    values = inp.values(home.get(ids[0], NOWHERE)[0], ids)
    photos = [inp.photo_in(i, values.get(i, 0.0), *home.get(i, NOWHERE), must=True, pinned=True) for i in ids]
    return sorted(photos, key=lambda p: (p.ts, p.id))


def _option(builder: Builder, sp: SpreadPlan) -> dict:
    pages = [[pl.photo for pl in pp.placements] for pp in sp.page_plans]
    return {
        "templates": [sp.template] if sp.template else [pp.template for pp in sp.page_plans],
        "pages": [pages[0] + pages[1]] if sp.template else pages,
        "cost": round(sp.cost, 3),
        "photos": [builder.body_photo(pl) for pp in sp.page_plans for pl in pp.placements],
    }
