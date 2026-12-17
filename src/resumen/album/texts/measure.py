"""Medir texto con las fuentes reales (Pillow), a 1000 px por em."""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from pathlib import Path

from PIL import ImageFont

from resumen.album.geometry.units import PT_MM

REF_PX = 1000  # cuerpo al que se mide (px por em)
_WEIGHT_AXIS = (b"Weight", "Weight", b"wght", "wght")


class FontMeasurer:
    """Anchuras, tinta y líneas base. Siempre sin interletraje: ver el docstring del paquete."""

    def __init__(self, font_paths: Mapping[str, Path]):
        self.font_paths = dict(font_paths)
        self._fonts: dict[tuple[str, int | None], ImageFont.FreeTypeFont] = {}
        self._axes: dict[str, list[dict] | None] = {}
        self._widths: dict[tuple, float] = {}
        self._boxes: dict[tuple, tuple[float, float, float, float]] = {}

    def _load(self, font_key: str) -> ImageFont.FreeTypeFont:
        # Maquetación básica: la misma en todos los equipos, tenga Pillow HarfBuzz o no
        return ImageFont.truetype(str(self.font_paths[font_key]), REF_PX, layout_engine=ImageFont.Layout.BASIC)

    def is_variable(self, font_key: str) -> bool:
        if font_key not in self._axes:
            f = self._load(font_key)
            try:
                self._axes[font_key] = f.get_variation_axes()
            except OSError:  # fuente estática
                self._axes[font_key] = None
        return self._axes[font_key] is not None

    def weight_for(self, font_key: str, weight: int | None) -> int | None:
        """Peso efectivo: solo en fuentes variables y dentro del rango de su eje."""
        if weight is None or not self.is_variable(font_key):
            return None
        ax = self._weight_axis(font_key)
        return int(min(max(weight, ax["minimum"]), ax["maximum"])) if ax else None

    def default_weight(self, font_key: str) -> int | None:
        """El peso con el que se ve la fuente si no se pide ninguno (None si no es variable)."""
        ax = self._weight_axis(font_key)
        return int(ax["default"]) if ax else None

    def _weight_axis(self, font_key: str) -> dict | None:
        axes = self._axes[font_key] if self.is_variable(font_key) else None
        return next((ax for ax in axes or () if ax["name"] in _WEIGHT_AXIS), None)

    def font(self, font_key: str, weight: int | None = None) -> ImageFont.FreeTypeFont:
        """Fuente a 1000 px/em con el peso pedido (una instancia por peso: la variación muta)."""
        w = self.weight_for(font_key, weight)
        key = (font_key, w)
        if key not in self._fonts:
            f = self._load(font_key)
            if w is not None:
                f.set_variation_by_axes(
                    [w if ax["name"] in _WEIGHT_AXIS else ax["default"] for ax in self._axes[font_key] or ()]
                )
            self._fonts[key] = f
        return self._fonts[key]

    def family(self, font_key: str) -> str:
        return self.font(font_key).getname()[0] or font_key

    def em_width(self, text: str, font_key: str, weight: int | None, tracking: float) -> float:
        """Anchura en em (a 1 pt = 1/72 in, multiplicar por el cuerpo)."""
        key = (text, font_key, self.weight_for(font_key, weight), tracking)
        if key not in self._widths:
            w = self.font(font_key, weight).getlength(text) / REF_PX if text else 0.0
            self._widths[key] = w + tracking * max(0, _letters(text) - 1)
        return self._widths[key]

    def measure(
        self,
        text: str,
        font_key: str,
        size_pt: float,
        weight: int | None = None,
        tracking: float = 0.0,
        line_height: float = 1.2,
    ) -> tuple[float, float]:
        """(anchura, interlineado) en mm de una línea. El tracking cuenta entre letras (n − 1)."""
        return (self.em_width(text, font_key, weight, tracking) * size_pt * PT_MM, size_pt * line_height * PT_MM)

    def ink_box(
        self, text: str, font_key: str, size_pt: float, weight: int | None = None, tracking: float = 0.0
    ) -> tuple[float, float, float, float]:
        """Caja de la tinta (mm) respecto al origen en la línea base: (x0, y0, x1, y1), y hacia
        abajo (y0 < 0 es por encima de la línea base)."""
        key = (text, font_key, self.weight_for(font_key, weight))
        if key not in self._boxes:
            self._boxes[key] = (
                tuple(v / REF_PX for v in self.font(font_key, weight).getbbox(text, anchor="ls"))
                if text.strip()
                else (0.0, 0.0, 0.0, 0.0)
            )
        x0, y0, x1, y1 = self._boxes[key]
        k = size_pt * PT_MM
        return (x0 * k, y0 * k, (x1 + tracking * max(0, _letters(text) - 1)) * k, y1 * k)

    def metrics(self, font_key: str, size_pt: float, weight: int | None = None) -> tuple[float, float, float]:
        """(ascendente, descendente, altura de mayúsculas) en mm."""
        f = self.font(font_key, weight)
        asc, desc = f.getmetrics()
        cap = -f.getbbox("H", anchor="ls")[1]
        k = size_pt * PT_MM / REF_PX
        return asc * k, desc * k, cap * k

    def baseline(self, font_key: str, size_pt: float, line_height: float = 1.2, weight: int | None = None) -> float:
        """Distancia (mm) del borde superior de una línea a su línea base, como en CSS:
        la tinta centrada en la línea con medio interlineado arriba y abajo."""
        asc, desc, _ = self.metrics(font_key, size_pt, weight)
        return (size_pt * line_height * PT_MM - (asc + desc)) / 2 + asc


def _letters(text: str) -> int:
    return sum(1 for c in text if not unicodedata.combining(c))
