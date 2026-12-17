"""Formato del libro: tamaño, sangrado, zonas seguras, pliegue y retícula (puro, testeado).

Convenciones de coordenadas (las usa todo el motor de maquetación y el contrato album.json):
- Milímetros. Origen arriba a la izquierda, x hacia la derecha, y hacia abajo.
- **Coordenadas de página:** el corte de la página es [0, W] × [0, H]; el sangrado se
  extiende a [-b, W + b] × [-b, H + b].
- **Coordenadas de pliego:** la página izquierda ocupa x ∈ [0, W] y la derecha x ∈ [W, 2W];
  el lomo está en x = W. Así una foto a doble página es un solo rectángulo.
- Página 1 = derecha suelta (tras la cubierta); páginas impares a la derecha, pares a la
  izquierda; la última (par) queda suelta a la izquierda. Pliegos: (None, 1), (2, 3), …, (N, None).
- El lado **interior** de una página es el del lomo (izquierda en las derechas y al revés).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Side = Literal["left", "right"]
Rect = tuple[float, float, float, float]  # x, y, w, h
EDGES = ("top", "bottom", "outer", "inner")


@dataclass(frozen=True)
class Margins:
    top: float
    bottom: float
    outer: float
    inner: float


@dataclass(frozen=True)
class BookSpec:
    name: str
    width: float  # una página, a corte (mm)
    height: float
    bleed: float
    safe: float  # distancia mínima al corte para textos y caras
    fold: float  # zona del pliegue a cada lado del lomo
    dpi_target: int
    dpi_min: int
    gutter: float  # medianil única entre elementos
    margins: Margins
    columns: int
    rows: int
    pages: int  # par; página 1 a la derecha, la última a la izquierda
    scale: float = 1.0  # tamaño respecto a 300 mm (para escalar tipografías)

    # --- páginas y pliegos ---------------------------------------------------
    @staticmethod
    def side(page: int) -> Side:
        return "right" if page % 2 == 1 else "left"

    def spreads(self) -> list[tuple[int | None, int | None]]:
        """[(None, 1), (2, 3), …, (N, None)] (N par)."""
        out: list[tuple[int | None, int | None]] = [(None, 1)]
        out += [(p, p + 1) for p in range(2, self.pages, 2)]
        out.append((self.pages, None))
        return out

    def page_x(self, side: Side) -> float:
        """Desplazamiento x de la página dentro del pliego."""
        return 0.0 if side == "left" else self.width

    def to_spread(self, rect: Rect, side: Side) -> Rect:
        x, y, w, h = rect
        return (x + self.page_x(side), y, w, h)

    def to_page(self, rect: Rect, side: Side) -> Rect:
        x, y, w, h = rect
        return (x - self.page_x(side), y, w, h)

    # --- zonas (coordenadas de página) ----------------------------------------
    def trim_box(self) -> Rect:
        return (0.0, 0.0, self.width, self.height)

    def bleed_box(self) -> Rect:
        b = self.bleed
        return (-b, -b, self.width + 2 * b, self.height + 2 * b)

    def safe_box(self, side: Side) -> Rect:
        """Donde pueden ir textos y caras: a `safe` del corte y fuera de la zona del pliegue."""
        inner = max(self.safe, self.fold)
        left = inner if side == "right" else self.safe
        right = self.safe if side == "right" else inner
        return (left, self.safe, self.width - left - right, self.height - 2 * self.safe)

    def content_box(self, side: Side) -> Rect:
        """Caja de la retícula (dentro de los márgenes)."""
        m = self.margins
        left = m.inner if side == "right" else m.outer
        right = m.outer if side == "right" else m.inner
        return (left, m.top, self.width - left - right, self.height - m.top - m.bottom)

    # --- retícula ---------------------------------------------------------------
    def col_width(self) -> float:
        _, _, w, _ = self.content_box("right")
        return (w - (self.columns - 1) * self.gutter) / self.columns

    def row_height(self) -> float:
        _, _, _, h = self.content_box("right")
        return (h - (self.rows - 1) * self.gutter) / self.rows

    def grid_rect(self, side: Side, col: float, row: float, colspan: float, rowspan: float) -> Rect:
        """Rectángulo (coordenadas de página) de un bloque de la retícula.

        `col` se cuenta desde el lado **interior** (lomo): en una página derecha, desde la
        izquierda de su caja de contenido; en una izquierda, el resultado se refleja. Así
        cada maqueta se define una vez y sale simétrica respecto al lomo.
        Admite fracciones (medio módulo) para composiciones finas.
        """
        cx, cy, _, _ = self.content_box("right")
        cw, rh, g = self.col_width(), self.row_height(), self.gutter
        x = cx + col * (cw + g)
        y = cy + row * (rh + g)
        w = colspan * cw + (colspan - 1) * g
        h = rowspan * rh + (rowspan - 1) * g
        if side == "left":
            x = self.width - x - w
        return (x, y, w, h)

    def extend_to_bleed(self, rect: Rect, side: Side, edges: frozenset[str] | set[str]) -> Rect:
        """Lleva los bordes pedidos del rectángulo (página) hasta el sangrado.

        `outer`/`inner` se refieren al lado exterior/interior (lomo) de la página.
        """
        x, y, w, h = rect
        x0, y0, x1, y1 = x, y, x + w, y + h
        b = self.bleed
        left_edge = "inner" if side == "right" else "outer"
        right_edge = "outer" if side == "right" else "inner"
        if "top" in edges:
            y0 = -b
        if "bottom" in edges:
            y1 = self.height + b
        if left_edge in edges:
            x0 = -b
        if right_edge in edges:
            x1 = self.width + b
        return (x0, y0, x1 - x0, y1 - y0)


def spec_from_config(acfg: dict, pages: int, fmt: str | None = None) -> BookSpec:
    """BookSpec desde la sección `album` de config.yaml y el nº de páginas del presupuesto."""
    name = fmt or acfg["format"]
    f = acfg["formats"][name]
    w, h = float(f["width_mm"]), float(f["height_mm"])
    scale = min(w, h) / 300.0
    p, g = acfg["print"], acfg["grid"]
    if pages < 2 or pages % 2:
        raise ValueError(f"El nº de páginas debe ser par y ≥ 2 (es {pages})")
    return BookSpec(
        name=name,
        width=w,
        height=h,
        bleed=float(p["bleed_mm"]),
        safe=float(p["safe_mm"]) * scale,
        fold=float(p["fold_mm"]) * scale,
        dpi_target=int(p["dpi_target"]),
        dpi_min=int(p["dpi_min"]),
        gutter=float(g["gutter_mm"]) * scale,
        margins=Margins(
            top=g["margin_top_mm"] * scale,
            bottom=g["margin_bottom_mm"] * scale,
            outer=g["margin_outer_mm"] * scale,
            inner=g["margin_inner_mm"] * scale,
        ),
        columns=int(g["columns"]),
        rows=int(g["rows"]),
        pages=pages,
        scale=scale,
    )
