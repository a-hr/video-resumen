"""Tabla de costes foto × hueco de un capítulo."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

from resumen.album import templates as T
from resumen.album.crop.cache import CropCache
from resumen.album.crop.window import Crop
from resumen.album.geometry.spec import BookSpec, Rect
from resumen.album.geometry.units import MM_PER_INCH

from .costs import dpi_penalty, prominence, prominence_cost, split_cost
from .library import PreparedTemplate
from .model import PhotoIn
from .settings import COMPONENTS, EPS, INF

BUCKET_ANCHOR = 0.75
"""Centro de una cubeta de aspectos: el 3:4 de casi todas las fotos y de los huecos verticales."""


def _bucket(aspect: float, step: float) -> float:
    """Aspecto representativo de su cubeta (escala logarítmica de paso `step`).

    Para evaluar, 0,746, 0,749 y 0,751 son el mismo recorte: compartirlo ahorra un tercio de
    las llamadas a crop.py (lo caro de la paginación). Las colocaciones finales usan el aspecto
    exacto del hueco. La rejilla de cubetas se centra en 3:4 (`BUCKET_ANCHOR`): centrada en 1,
    tenía un borde en 0,7505 y los huecos 3:4 (0,750 y 0,751) se evaluaban como 0,743 o 0,758,
    con un recorte ficticio del 1 % justo en el caso más común (foto 3:4 en hueco 3:4).
    """
    if step <= 0:
        return round(aspect, 3)
    k = round(math.log(aspect / BUCKET_ANCHOR) / math.log1p(step))
    return round(BUCKET_ANCHOR * math.exp(k * math.log1p(step)), 3)


# --- costes foto × hueco ----------------------------------------------------------------


class ChapterTable:
    """Las fotos del capítulo en arrays y la tabla de costes por maqueta (memorizada)."""

    def __init__(self, photos: list[PhotoIn], spec: BookSpec, crops: CropCache, c: Mapping[str, Any]):
        self.photos, self.spec, self.crops, self.c = photos, spec, crops, c
        n = self.n = len(photos)
        self.ids = [p.id for p in photos]
        self.must = np.array([p.must or p.pinned for p in photos], dtype=bool)
        self.pinned = np.array([p.pinned for p in photos], dtype=bool)
        self.reserve = ~self.must
        self.value = np.clip(np.array([p.value for p in photos], dtype=float), 0.0, 1.0)
        self.aspect = np.array([p.aspect for p in photos], dtype=float)
        px = [crops.size(p.id) for p in photos]
        self.px_w = np.array([w for w, _ in px], dtype=float)
        self.px_h = np.array([h for _, h in px], dtype=float)
        self.lab = np.array([p.lab if p.lab is not None else (np.nan,) * 3 for p in photos], dtype=float).reshape(n, 3)
        self.has_lab = ~np.isnan(self.lab).any(1)
        codes: dict[str, int] = {}
        self.scene = np.array([codes.setdefault(p.scene, len(codes)) for p in photos], dtype=np.int64)
        self.scene_names = list(codes)
        self.label = np.array([p.label_scene for p in photos], dtype=bool)
        # Saltos: fijada imposible, elegida ∝ valor, reserva gratis
        self.skip = np.where(self.pinned, INF, np.where(self.must, c["w_skip"] * (0.5 + self.value), 0.0))
        # «Puede empezar escena aquí»: primera de su escena o solo reservas antes (que podrían saltarse)
        start = np.ones(n, dtype=bool)
        for i in range(1, n):
            if self.scene[i] == self.scene[i - 1]:
                j = i - 1
                while j >= 0 and self.scene[j] == self.scene[i] and not self.must[j]:
                    j -= 1
                start[i] = j < 0 or self.scene[j] != self.scene[i]
        self.start = start
        # Escena partida entre pliegos (el corte antes de la foto i cae dentro de su escena)
        self.split = np.zeros(n + 1)
        for i in range(1, n):
            if self.scene[i] == self.scene[i - 1]:
                same = self.scene == self.scene[i]
                before = int((self.must & same)[:i].sum())
                after = int((self.must & same)[i:].sum())
                self.split[i] = split_cost(before + after, min(before, after), c)
        self._keys: dict[tuple, dict[str, np.ndarray]] = {}
        self._tables: dict[int, tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]] = {}

    # Recortes por clave (aspecto, franja, zona segura), para todas las fotos
    def _cover(self, aspect: float, band, safe) -> dict[str, np.ndarray]:
        key = (aspect, band, safe)
        got = self._keys.get(key)
        if got is not None:
            return got
        n, c = self.n, self.c
        r = aspect / self.aspect
        kept_a = np.minimum(r, 1 / r)
        forbid = kept_a < c["min_kept"] - EPS
        out = {k: np.zeros(n) for k in ("cost", "cw", "ch", "cut", "band")}
        out["forbid"], out["kept_a"] = forbid, kept_a
        for p in range(n):
            if forbid[p]:
                continue
            cr = self.crops.get(self.ids[p], aspect, band=band, safe=safe)
            out["cost"][p], out["cut"][p], out["band"][p] = cr.cost, cr.faces_cut, cr.faces_in_band
            out["cw"][p], out["ch"][p] = cr.rect[2], cr.rect[3]
        self._keys[key] = out
        return out

    def table(self, tp: PreparedTemplate) -> tuple[np.ndarray, dict[str, np.ndarray], np.ndarray]:
        """(coste n × tipos, componentes n × tipos, área de página n × tipos) de una maqueta."""
        got = self._tables.get(id(tp))
        if got is not None:
            return got
        n, c, spec = self.n, self.c, self.spec
        nt = len(tp.type_sig)
        comps = {k: np.zeros((n, nt)) for k in COMPONENTS}
        area = np.zeros((n, nt))
        page_area = spec.width * spec.height
        for ty, sig in enumerate(tp.type_sig):
            slot = tp.res.slots[tp.type_slots[ty][0]]
            if sig[0] == "cover":
                d = self._cover(_bucket(sig[1], float(c["aspect_step"])), sig[2], sig[3])
                w_mm, h_mm = slot.rect[2], slot.rect[3]
                dpi = np.minimum(d["cw"] * self.px_w * MM_PER_INCH / w_mm, d["ch"] * self.px_h * MM_PER_INCH / h_mm)
                a = slot.area * (2.0 if tp.side == "spread" else 1.0)
                ok = ~d["forbid"]
                comps["crop"][:, ty] = c["w_crop"] * np.where(ok, d["cost"], 1.0 - d["kept_a"])
                comps["faces"][:, ty] = np.where(ok, c["w_face_cut"] * d["cut"] + c["w_face_fold"] * d["band"], 0.0)
                comps["dpi"][:, ty] = np.where(ok, dpi_penalty(dpi, spec, c), 0.0)
                comps["forbidden"][:, ty] = np.where(ok, 0.0, c["w_forbidden"])
                area[:, ty] = a
            else:
                for p in range(n):
                    fr, cr = self.contain(tp, tp.type_slots[ty][0], p)
                    dpi = min(self.px_w[p] * MM_PER_INCH / fr[2], self.px_h[p] * MM_PER_INCH / fr[3])
                    comps["crop"][p, ty] = c["w_crop"] * cr.cost
                    comps["faces"][p, ty] = c["w_face_cut"] * cr.faces_cut + c["w_face_fold"] * cr.faces_in_band
                    comps["dpi"][p, ty] = float(dpi_penalty(dpi, spec, c))
                    area[p, ty] = fr[2] * fr[3] / page_area
        comps["prominence"] = prominence_cost(self.value[:, None], prominence(area, c), c)
        edges = [bool(tp.res.slots[slots[0]].edges) for slots in tp.type_slots]
        comps["bleed"] = np.tile(c["w_bleed"] * np.array(edges, dtype=float), (n, 1))
        comps["reserve"] = np.repeat((c["w_reserve"] * self.reserve)[:, None], nt, axis=1)
        cost = sum(comps[k] for k in COMPONENTS)
        out = (cost, comps, area)
        self._tables[id(tp)] = out
        return out

    def contain(self, tp: PreparedTemplate, slot_index: int, p: int) -> tuple[Rect, Crop]:
        """Marco real (mm, coordenadas de la maqueta) y recorte (la foto entera) de un paspartú."""
        slot = tp.res.slots[slot_index]
        spine = self.spec.width if tp.side == "spread" else None
        fr = T.fit_contain(slot.rect, float(self.aspect[p]), slot.align, tp.side, spine_x=spine)  # type: ignore[arg-type]
        return fr, self.crops.full(self.ids[p], T.band_of(fr, self.spec, tp.side))  # type: ignore[arg-type]
