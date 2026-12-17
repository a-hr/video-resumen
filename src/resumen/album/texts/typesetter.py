"""Motor tipográfico: los estilos del álbum y cómo se compone un texto en su caja."""

from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from typing import Literal

from resumen.album.geometry.spec import Rect
from resumen.album.geometry.units import PT_MM
from resumen.album.models import Style, TextElement
from resumen.core.config import merge
from resumen.core.paths import absolute, rel

from .defaults import DEFAULTS, STYLE_BASE, STYLE_DEFAULTS
from .measure import FontMeasurer
from .wrapping import cents, largest_fit, squash, wrap_text

FLOOR_PT = 3.0  # por debajo de esto un texto no se compone: se omite

Align = Literal["left", "center", "right"]
VAlign = Literal["top", "middle", "bottom"]


@dataclass(frozen=True)
class Block:
    """Un texto compuesto: líneas, cuerpo y su geometría vertical (mm, respecto a su caja).

    La caja mide `height` = nº de líneas × interlineado. `cap_top` es la altura de las
    mayúsculas de la primera línea y `first_baseline`/`last_baseline` las líneas base.
    `top`/`bottom` delimitan lo que ocupa el bloque: su caja y el «ojo» de la fuente
    (ascendente de la primera línea, descendente de la última, o la tinta si va más allá).
    Se colocan los textos por ahí y no por la tinta para que la posición no dependa de las
    letras («Roma» y «Ávila» a la misma altura). `ink_top`/`ink_bottom`: tinta real (con
    interlineado corto, como en los títulos, se sale un poco de la caja).
    """

    style: str
    lines: tuple[str, ...]
    size_pt: float
    line_height: float
    width: float
    height: float
    cap_top: float
    first_baseline: float
    last_baseline: float
    top: float
    bottom: float
    ink_top: float
    ink_bottom: float

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


class Typesetter(FontMeasurer):
    """Mide y compone textos con las fuentes del álbum.

    `style_cfg` es `album.style` de config.yaml (paper, ink, muted, fonts, sizes_pt y,
    opcional, text: retoques por estilo); `scale` = `BookSpec.scale` (formato / 300 mm);
    `cfg` = `album.texts` (ver `DEFAULTS`).
    """

    def __init__(self, style_cfg: dict, scale: float = 1.0, cfg: dict | None = None):
        super().__init__({k: absolute(p) for k, p in style_cfg["fonts"].items()})
        self.scale = float(scale)
        self.cfg = merge(DEFAULTS, cfg or {})
        self.colors = {
            k: style_cfg.get(k, d) for k, d in (("paper", "#ffffff"), ("ink", "#23211e"), ("muted", "#8a847a"))
        }
        sizes = style_cfg.get("sizes_pt") or {}
        extra = style_cfg.get("text") or {}
        self.styles: dict[str, dict] = {}
        for key in {**STYLE_DEFAULTS, **extra}:
            st = {**STYLE_BASE, **STYLE_DEFAULTS.get(key, {}), **extra.get(key, {})}
            if key in sizes:
                st["size"] = float(sizes[key])
            if "size" not in st or st["font"] not in self.font_paths:
                raise ValueError(f"Estilo de texto «{key}» incompleto o con fuente desconocida")
            self.styles[key] = st

    # --- estilos ---
    def style(self, style_key: str) -> dict:
        return self.styles[style_key]

    def size(self, style_key: str) -> float:
        """Cuerpo (pt) del estilo para este formato, con el mínimo legible."""
        base = self.styles[style_key]["size"]
        return round(max(base * self.scale, min(base, self.cfg["min_legible_pt"])), 2)

    def color(self, name: str) -> str:
        return self.colors.get(name, name)

    def cased(self, text: str, style_key: str) -> str:
        """NFC (los nombres de macOS llegan en NFD), espacios normalizados y mayúsculas si toca."""
        text = unicodedata.normalize("NFC", text or "")
        lines = [squash(line) for line in text.split("\n")]
        text = "\n".join(lines).strip("\n")
        return text.upper() if self.styles[style_key]["case"] == "upper" else text

    # --- composición de un bloque ---
    def fit(
        self,
        text: str,
        font_key: str,
        max_w_mm: float,
        size_pt: float,
        min_pt: float,
        weight: int | None = None,
        tracking: float = 0.0,
    ) -> float:
        """Mayor cuerpo ≤ `size_pt` con el que `text` cabe en una línea de `max_w_mm`;
        `min_pt` si ni así cabe (entonces hay que partirlo)."""
        unit = self.em_width(text, font_key, weight, tracking) * PT_MM
        if unit * size_pt <= max_w_mm + 1e-9:  # cabe a su cuerpo (aunque no sea de décimas: 30,67)
            return max(min_pt, size_pt)
        best = min(size_pt, max_w_mm / unit)
        tenths = math.floor(best * 10 + 1e-6)
        while tenths > 0 and unit * tenths / 10 > max_w_mm:  # redondeo: nunca por encima
            tenths -= 1
        return max(min_pt, tenths / 10)

    def wrap(
        self,
        text: str,
        font_key: str,
        size_pt: float,
        max_w_mm: float,
        weight: int | None = None,
        tracking: float = 0.0,
    ) -> list[str]:
        """Las líneas de `text` en una columna de `max_w_mm` (ver `wrapping`)."""
        limit = max_w_mm / (size_pt * PT_MM)  # en em

        def width(s: str) -> float:
            return self.em_width(s, font_key, weight, tracking)

        return wrap_text(text, limit, width, self.cfg["short_word_penalty"])

    def _block_at(self, style: str, lines: list[str], size: float) -> Block:
        st = self.styles[style]
        font, weight, tr, lh_k = st["font"], st["weight"], st["tracking"], st["line_height"]
        lh = size * lh_k * PT_MM
        base = self.baseline(font, size, lh_k, weight)
        asc, desc, cap = self.metrics(font, size, weight)
        width = max(self.measure(line, font, size, weight, tr)[0] for line in lines)
        last_base = (len(lines) - 1) * lh + base
        ink_top = min(base + self.ink_box(line, font, size, weight, tr)[1] for line in lines[:1])
        ink_bottom = max(last_base + self.ink_box(line, font, size, weight, tr)[3] for line in lines[-1:])
        return Block(
            style=style,
            lines=tuple(lines),
            size_pt=size,
            line_height=lh_k,
            width=width,
            height=len(lines) * lh,
            cap_top=base - cap,
            first_baseline=base,
            last_baseline=last_base,
            top=min(base - asc, ink_top, 0.0),
            bottom=max(last_base + desc, ink_bottom, len(lines) * lh),
            ink_top=ink_top,
            ink_bottom=ink_bottom,
        )

    def block(
        self,
        text: str,
        style: str,
        max_w: float,
        max_h: float = math.inf,
        *,
        size_pt: float | None = None,
        max_lines: int | None = None,
    ) -> Block | None:
        """Compone `text` en una columna de `max_w` × `max_h` mm con el estilo dado.

        Regla: a su tamaño si cabe. Si no, se reduce hasta `min_ratio`; si para caber en una
        línea habría que bajar de `prefer_fewer_lines` × el tamaño que tendría partido en
        líneas equilibradas (hasta `max_lines`), se parte. Si ni al mínimo cabe (una palabra
        larguísima, poco alto), se sigue reduciendo: nunca se sale de la caja. None si ni a
        `FLOOR_PT` cabe o no hay texto.
        """
        st = self.styles[style]
        text = self.cased(text, style)
        if not text.strip():
            return None
        font, weight, tr, lh_k = st["font"], st["weight"], st["tracking"], st["line_height"]
        base = cents(size_pt or self.size(style))
        lo = min(base, max(base * st["min_ratio"], min(self.cfg["min_legible_pt"], base)))
        kmax = max(max_lines or st["max_lines"], text.count("\n") + 1)
        paras = text.split("\n")

        def layout(s: float, single: bool) -> list[str] | None:
            lines = paras if single else self.wrap(text, font, s, max_w, weight, tr)
            if len(lines) > kmax or len(lines) * s * lh_k * PT_MM > max_h + 1e-9:
                return None
            if any(self.measure(line, font, s, weight, tr)[0] > max_w + 1e-9 for line in lines):
                return None
            return lines

        whole = largest_fit(lo, base, lambda s: layout(s, True))
        if whole and whole[0] >= base - 1e-9:
            return self._block_at(style, whole[1], whole[0])
        split = largest_fit(lo, base, lambda s: layout(s, False)) if kmax > len(paras) else None
        if whole and (split is None or whole[0] >= self.cfg["prefer_fewer_lines"] * split[0]):
            return self._block_at(style, whole[1], whole[0])
        if split:
            return self._block_at(style, split[1], split[0])
        rescue = largest_fit(FLOOR_PT, lo, lambda s: layout(s, False)) or largest_fit(
            FLOOR_PT, lo, lambda s: layout(s, True)
        )
        return self._block_at(style, rescue[1], rescue[0]) if rescue else None

    # --- elementos ---
    def element(
        self,
        id: str,
        pages: list[int],
        rect: Rect,
        text: str,
        style: str,
        *,
        size_pt: float | None = None,
        align: Align = "left",
        valign: VAlign = "top",
        color: str | None = None,
    ) -> dict:
        """TextElement (dict validado con pydantic) con la tipografía del estilo.

        `text` puede traer saltos «\\n» (los decide `block`); se pasa a mayúsculas si el estilo
        lo pide. El peso solo se indica en fuentes variables.
        """
        st = self.styles[style]
        el = TextElement(
            id=id,
            pages=pages,
            rect=tuple(round(v, 3) for v in rect),
            text=self.cased(text, style),
            style=style,
            font=st["font"],
            weight=self.weight_for(st["font"], st["weight"]),
            size_pt=round(size_pt or self.size(style), 2),
            line_height=st["line_height"],
            tracking=st["tracking"],
            align=align,
            valign=valign,
            color=self.color(color or st["color"]),
        )
        return el.model_dump()

    def block_element(self, id: str, pages: list[int], rect: Rect, block: Block, align: Align) -> dict:
        return self.element(id, pages, rect, block.text, block.style, size_pt=block.size_pt, align=align)

    def style_doc(self, name: str = "clasico") -> dict:
        """`Style` del contrato: colores y fuentes (familia, ruta relativa, si es variable)."""
        fonts = [
            {"key": k, "family": self.family(k), "path": rel(p), "variable": self.is_variable(k)}
            for k, p in self.font_paths.items()
        ]
        return Style(
            name=name, paper=self.colors["paper"], ink=self.colors["ink"], muted=self.colors["muted"], fonts=fonts
        ).model_dump()
