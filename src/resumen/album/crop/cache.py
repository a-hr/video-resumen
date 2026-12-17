"""Recortes cacheados por foto y hueco."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from resumen.album.geometry.framing import faces_in, frame_quad, quad_area, quad_bounds, quad_px
from resumen.album.geometry.units import MM_PER_INCH

from .faces import PhotoZones, prepare_photo
from .score import Windows, score_windows
from .settings import Band, config
from .solve import full_window, solve_window
from .window import Crop, clean_rect, effective_dpi, norm_band, norm_safe, refit, round_zone


def photo_inputs(
    assets: Iterable[Mapping[str, Any]],
    analysis: Mapping[str, Any] | None = None,
    album_features: Mapping[str, Any] | None = None,
) -> dict[str, dict[str, Any]]:
    """Lo que necesita el recorte de cada foto, desde los JSON de la caché ya cargados.

    `analysis` y `album_features` son los ficheros completos (analysis.json y
    album_features.json, con su clave `features`); si falta algo, sin caras / sin saliencia.
    """
    fa = (analysis or {}).get("features", {})
    fb = (album_features or {}).get("features", {})
    return {
        a["id"]: {
            "width": int(a["width"]),
            "height": int(a["height"]),
            "faces": (fa.get(a["id"]) or {}).get("faces") or [],
            "saliency": (fb.get(a["id"]) or {}).get("saliency"),
        }
        for a in assets
    }


class CropCache:
    """Memo de recortes para la paginación (miles de consultas sobre pocos aspectos distintos).

    `photos`: id → {width, height, faces, saliency} (ver `photo_inputs`). Clave del memo:
    (foto, aspecto redondeado a 3 decimales, franja y zona segura redondeadas a 3). Se calcula
    con los valores **redondeados**, así el resultado no depende del orden de las consultas, y
    se ajusta al aspecto exacto del hueco con `refit`: encoge la ventana ≤ 0,0005 / aspecto
    (0,07 % en 0,75; 0,17 % en una tira de 0,3), invisible. `full` memoriza también los `contain`.
    """

    def __init__(self, photos: Mapping[str, Mapping[str, Any]], cfg: Mapping[str, Any] | None = None) -> None:
        self.cfg = config(cfg)
        self._photos = photos
        self._prep: dict[str, PhotoZones] = {}
        self._memo: dict[tuple, Crop] = {}
        self.hits = 0
        self.misses = 0

    def __len__(self) -> int:
        return len(self._memo)

    def _photo(self, photo_id: str) -> PhotoZones:
        ph = self._prep.get(photo_id)
        if ph is None:
            p = self._photos[photo_id]
            ph = prepare_photo(int(p["width"]), int(p["height"]), p.get("faces"), p.get("saliency"), self.cfg)
            self._prep[photo_id] = ph
        return ph

    def size(self, photo_id: str) -> tuple[int, int]:
        ph = self._photo(photo_id)
        return ph.w, ph.h

    def faces(self, photo_id: str) -> list[list[float]]:
        """Caras importantes de la foto, como x, y, w, h normalizados (para vistas y avisos)."""
        return [[x0, y0, x1 - x0, y1 - y0] for x0, y0, x1, y1 in self._photo(photo_id).faces.tolist()]

    def get(self, photo_id: str, aspect: float, band: Band | None = None, safe: Sequence[float] | None = None) -> Crop:
        if not aspect > 0:
            raise ValueError(f"Aspecto no válido: {aspect}")
        kb, ks = round_zone(norm_band(band)), round_zone(norm_safe(safe))
        key = (photo_id, round(float(aspect), 3), kb, ks)
        ph = self._photo(photo_id)
        crop = self._memo.get(key)
        if crop is None:
            self.misses += 1
            crop = self._memo[key] = solve_window(ph, key[1], norm_band(kb), norm_safe(ks), self.cfg)
        else:
            self.hits += 1
        return refit(crop, ph.w, ph.h, float(aspect), self.cfg)

    def full(self, photo_id: str, band: Band | None = None, safe: Sequence[float] | None = None) -> Crop:
        """`full_frame` memorizado (huecos `contain`): sin memo costaba casi lo que un recorte."""
        b, sz = norm_band(band), norm_safe(safe)
        key = (photo_id, None, b, sz)
        crop = self._memo.get(key)
        if crop is None:
            self.misses += 1
            # Sin saliencia, como full_frame: con la foto entera no cuenta y así el resultado es idéntico.
            crop = self._memo[key] = full_window(replace(self._photo(photo_id), grid=None), b, sz, self.cfg)
        else:
            self.hits += 1
        return crop

    def manual(self, photo_id: str, aspect: float, x: float, y: float, zoom: float, band: Band | None = None) -> Crop:
        """Encuadre del usuario: ventana del aspecto del hueco, `zoom` veces más pequeña que la
        mayor posible y centrada en (x, y) sin salirse de la foto. Solo se miden las caras."""
        ph = self._photo(photo_id)
        rel = float(aspect) * ph.h / ph.w  # aspecto de la ventana en coordenadas normalizadas
        w, h = (1.0, 1.0 / rel) if rel >= 1 else (rel, 1.0)
        w, h = w / max(1.0, zoom), h / max(1.0, zoom)
        x0, y0 = min(max(x - w / 2, 0.0), 1 - w), min(max(y - h / 2, 0.0), 1 - h)
        rect = clean_rect(x0, y0, w, h)
        if not len(ph.faces):
            return Crop(rect=rect, kept=w * h, saliency_kept=1.0, faces_cut=0, faces_in_band=0, cost=0.0)
        window = Windows.one(x0, y0, w, h)
        r = score_windows(replace(ph, grid=None), window, norm_band(band), None, self.cfg)
        return Crop(
            rect=rect,
            kept=w * h,
            saliency_kept=1.0,
            faces_cut=int(r["cut"][0]),
            faces_in_band=int(r["in_band"][0]),
            cost=0.0,
        )

    def turned(self, photo_id: str, aspect: float, own: Mapping[str, Any], band: Band | None = None) -> Crop:
        """Encuadre del usuario con algún giro (`own`: los argumentos de `framing.frame_quad`)."""
        w, h = self.size(photo_id)
        quad = frame_quad(aspect, w, h, **own)
        cut, folded = faces_in(quad, self.faces(photo_id), norm_band(band))
        return Crop(
            rect=quad_bounds(quad),
            kept=quad_area(quad),
            saliency_kept=1.0,
            faces_cut=cut,
            faces_in_band=folded,
            cost=0.0,
            quad=quad,
        )

    def dpi(self, photo_id: str, crop: Crop, w_mm: float, h_mm: float) -> float:
        w, h = self.size(photo_id)
        if crop.quad:
            pw, ph = quad_px(crop.quad, w, h)
            return min(pw / w_mm, ph / h_mm) * MM_PER_INCH
        return effective_dpi(crop.rect, w, h, w_mm, h_mm)
