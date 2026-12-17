"""Capítulos a medida (tamaños, caras y escenas) para probar la paginación."""

from resumen.album.crop.cache import CropCache
from resumen.album.geometry.spec import spec_from_config
from resumen.album.pagination.model import PhotoIn
from resumen.album.pagination.settings import DEFAULTS
from resumen.core.config import load_config

ACFG = load_config()["album"]


CROP_CFG = ACFG.get("crop")


CFG = dict(DEFAULTS)


SPEC = spec_from_config(ACFG, 40)


PORTRAIT = (3024, 4032)


LANDSCAPE = (4032, 3024)


FACE = [[0.42, 0.30, 0.16, 0.12, 0.9]]  # una cara centrada (retrato)


def make(spec_list, *, labels=True, values=None):
    """Fotos y su CropCache desde [(escena, nº, tamaño, caras, must), …] en orden cronológico."""
    photos, inputs = [], {}
    k = 0
    for scene, count, size, faces, must in spec_list:
        for _ in range(count):
            pid = f"IMG_{k:03d}"
            w, h = size
            inputs[pid] = {"width": w, "height": h, "faces": faces, "saliency": None}
            v = values[k] if values else round(0.3 + 0.6 * ((k * 37) % 11) / 10, 3)
            photos.append(
                PhotoIn(
                    id=pid,
                    scene=scene,
                    ts=float(k),
                    value=v,
                    must=must,
                    pinned=False,
                    aspect=w / h,
                    lab=(60.0, 0.0, 5.0),
                    label_scene=labels,
                )
            )
            k += 1
    return photos, CropCache(inputs, CROP_CFG)


def placed_ids(plan):
    return [pl.photo for sp in plan.spreads for pp in sp.page_plans for pl in pp.placements]


def page_photos(plan):
    """Fotos de cada página (las de una maqueta de pliego, en su página izquierda)."""
    return [[pl.photo for pl in pp.placements] for sp in plan.spreads for pp in sp.page_plans]


def scenes_by_spread(plan, photos):
    scene = {p.id: p.scene for p in photos}
    out: dict[str, set[int]] = {}
    for si, sp in enumerate(plan.spreads):
        for pp in sp.page_plans:
            for pl in pp.placements:
                out.setdefault(scene[pl.photo], set()).add(si)
    return out
