"""Montaje de los elementos de un pliego."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from resumen.album import templates as T
from resumen.album.crop.cache import CropCache
from resumen.album.crop.window import Crop
from resumen.album.geometry.spec import BookSpec
from resumen.album.live import sequence_frames
from resumen.album.models import image_doc
from resumen.album.pagination.costs import dpi_penalty
from resumen.album.pagination.model import Placement
from resumen.album.photo_warnings import photo_warnings

from .inputs import BookInputs


def mm(x: float) -> float:
    return round(x, 3) if math.isfinite(x) else x


@dataclass
class Single:
    """Una foto sola en una página especial (portada, apertura, cierre) ya colocada."""

    template: str
    rect: tuple[float, float, float, float]  # mm de página
    crop: Crop
    dpi: float
    fit: str
    size: str
    edges: tuple[str, ...]
    cost: float


class Builder:
    """Monta las fotos de album.json, en coordenadas de pliego y con el encuadre del usuario."""

    def __init__(self, inp: BookInputs, spec: BookSpec, crops: CropCache):
        self.spec, self.crops = spec, crops
        self.assets, self.items, self.edits, self.live_t = inp.assets, inp.items, inp.edits, inp.live_t
        self.lcfg = inp.cfg["layout"]
        self.cat = T.catalog()

    def aspect(self, photo_id: str) -> float:
        w, h = self.crops.size(photo_id)
        return w / h

    def single(self, template_ids: list[str], photo_id: str, page: int) -> Single:
        """La mejor de varias maquetas de una foto para esta página (a sangre o con paspartú).

        A sangre se prefiere (`mat_bias` es lo que «cuesta» el paspartú): solo se renuncia si el
        recorte corta caras, pierde mucho o la resolución no llega.
        """
        side = self.spec.side(page)
        if (own := self.edits.templates.get(photo_id)) in template_ids:
            template_ids = [own]
        best: Single | None = None
        for tid in template_ids:
            res = T.resolve(self.cat[tid], self.spec, side)
            slot = res.slots[0]
            if slot.fit == "contain":
                rect = T.fit_contain(slot.rect, self.aspect(photo_id), slot.align, side)
                crop = self.crops.full(photo_id, T.band_of(rect, self.spec, side))
                bias = self.lcfg["mat_bias"]
            else:
                rect = slot.rect
                safe = None if tuple(slot.face_box) == (0.0, 0.0, 1.0, 1.0) else slot.face_box
                crop = self.crops.get(photo_id, slot.aspect, band=slot.band, safe=safe)
                bias = 0.0
            dpi = self.crops.dpi(photo_id, crop, rect[2], rect[3])
            cost = crop.cost + float(dpi_penalty(dpi, self.spec, self.lcfg)) + bias
            if best is None or cost < best.cost - 1e-9:
                best = Single(tid, rect, crop, dpi, slot.fit, slot.size, slot.edges, cost)
        assert best is not None
        return best

    def photo(
        self,
        photo_id: str,
        rect_spread,
        crop: Crop,
        dpi: float,
        *,
        pages: list[int],
        fit: str,
        size: str,
        edges,
        role: str,
        scene: str | None,
    ) -> dict:
        # El encuadre a mano se aplica al final: no influye en la maqueta, así ajustar una foto
        # no mueve nada más del libro.
        own = self.edits.crops.get(photo_id)
        if own:
            crop = self.manual_crop(photo_id, rect_spread, crop)
            dpi = self.crops.dpi(photo_id, crop, rect_spread[2], rect_spread[3])
        frames = self.sequence(photo_id, rect_spread, pages) if role != "cover" else []
        if frames:
            crop = replace(self.crops.full(photo_id, None), faces_cut=sum(f.pop("faces_cut") for f in frames))
            dpi, own = min(f["dpi"] for f in frames), None
        return {
            "type": "photo",
            "id": f"ph-{photo_id}",
            "pages": pages,
            "rect": tuple(mm(v) for v in rect_spread),
            "photo_id": photo_id,
            "image": image_doc(self.assets[photo_id]),
            "crop": crop_doc(crop),
            "quad": quad_doc(crop),
            "fit": fit,
            "bleed": list(edges),
            "size": size,
            "role": role,
            "scene": scene,
            "dpi": round(dpi, 1),
            "kept": round(crop.kept, 4),
            "crop_manual": bool(own),
            "live_t": self.live_t.get(photo_id),
            "frames": frames,
            "warnings": photo_warnings(dpi, crop, self.spec),
        }

    def sequence(self, photo_id: str, rect_spread, pages: list[int]) -> list[dict]:
        """La secuencia que pidió el usuario, en el hueco de la foto: no mueve nada más del libro."""
        times = self.edits.frames.get(photo_id) or ()
        if len(times) < 2 or len(pages) > 1 or not self.assets[photo_id].get("video"):
            return []
        sp = self.spec
        trim = ((pages[0] % 2) * sp.width, 0.0, sp.width, sp.height)
        return sequence_frames(self.assets[photo_id], list(times), rect_spread, sp.gutter, trim, self.crops.cfg)

    def manual_crop(self, photo_id: str, rect_spread, auto: Crop) -> Crop:
        """El encuadre del usuario en este marco (o el automático si no ha tocado la foto)."""
        own = self.edits.crops.get(photo_id)
        if not own:
            return auto
        w, h = self.crops.size(photo_id)
        aspect = (auto.rect[2] * w) / (auto.rect[3] * h)  # el del marco, exacto
        band = T.band_of(rect_spread, self.spec, "spread")
        zoom = min(own.zoom, float(self.lcfg["max_zoom"]))
        if own.turned:
            return self.crops.turned(photo_id, aspect, {**own.model_dump(), "zoom": zoom}, band)
        return self.crops.manual(photo_id, aspect, own.x, own.y, zoom, band)

    def single_photo(self, sg: Single, photo_id: str, page: int, role: str, scene: str | None) -> dict:
        side = self.spec.side(page)
        return self.photo(
            photo_id,
            self.spec.to_spread(sg.rect, side),
            sg.crop,
            sg.dpi,
            pages=[page],
            fit=sg.fit,
            size=sg.size,
            edges=sg.edges,
            role=role,
            scene=scene,
        )

    def body_photo(self, pl: Placement, scene: str | None = None) -> dict:
        """Una foto de cuerpo, donde la puso la paginación."""
        return self.photo(
            pl.photo,
            pl.rect,
            pl.crop,
            pl.dpi,
            pages=list(pl.pages),
            fit=pl.fit,
            size=pl.size,
            edges=pl.bleed,
            role="body",
            scene=scene,
        )

    def areas(self, template_id: str, page: int) -> dict:
        return dict(T.resolve(self.cat[template_id], self.spec, self.spec.side(page)).areas)

    def caption_photos(self, ids: list[str]) -> list[dict]:
        return [{"taken_at": self.assets[i].get("taken_at"), "geo": (self.items.get(i) or {}).get("geo")} for i in ids]


def crop_doc(crop: Crop) -> tuple[float, ...]:
    return tuple(round(v, 5) for v in crop.rect)


def quad_doc(crop: Crop) -> list | None:
    return [tuple(round(v, 6) for v in p) for p in crop.quad] if crop.quad else None


def spread_doc(
    index: int,
    kind: str,
    pages,
    templates,
    elements,
    *,
    chapter=None,
    scenes=(),
    cost=0.0,
    detail=None,
    texts=(),
    locked=False,
) -> dict:
    return {
        "index": index,
        "kind": kind,
        "pages": tuple(pages),
        "chapter": chapter,
        "scenes": list(scenes),
        "locked": locked,
        "texts": list(texts),
        "templates": list(templates),
        "cost": round(cost, 3),
        "cost_detail": {k: round(v, 3) for k, v in (detail or {}).items()},
        "elements": elements,
    }


def editable_text(key: str, kind: str, page: int, value: str | None, auto: str | None) -> dict:
    return {"key": key, "kind": kind, "page": page, "value": value or "", "auto": auto or value or ""}
