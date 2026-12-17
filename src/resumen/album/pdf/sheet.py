"""Dibujar en una página, en milímetros."""

from __future__ import annotations

from pathlib import Path

from resumen.album.geometry.units import PT_MM, PT_PER_MM
from resumen.album.models import CityBase, MapElement, TextElement
from resumen.core.jsonio import read_json
from resumen.core.paths import absolute

from .errors import RenderError
from .fonts import Fonts


class Sheet:
    """Una página de PDF en milímetros con origen arriba a la izquierda **del corte**.

    `dx` es lo que hay que restar a las x de los elementos (coordenadas de pliego).
    """

    def __init__(self, canvas, fonts: Fonts, width: float, height: float, bleed: float, paper: str):
        self.c, self.fonts = canvas, fonts
        self.w, self.h, self.b, self.paper = width, height, bleed, paper
        self.dx = 0.0

    def begin(self, dx: float = 0.0) -> None:
        self.dx = dx
        W, H, b = (self.w + 2 * self.b) * PT_PER_MM, (self.h + 2 * self.b) * PT_PER_MM, self.b * PT_PER_MM
        self.c.setPageSize((W, H))
        self.c.setBleedBox((0, 0, W, H))
        self.c.setTrimBox((b, b, W - b, H - b))
        if self.paper.lower() not in ("#fff", "#ffffff"):
            self.c.setFillColor(self.paper)
            self.c.rect(0, 0, W, H, stroke=0, fill=1)

    def x(self, v: float) -> float:
        return (v - self.dx + self.b) * PT_PER_MM

    def y(self, v: float) -> float:
        return (self.h + self.b - v) * PT_PER_MM

    def photo(self, rect, path: Path) -> None:
        x, y, w, h = rect
        self.c.drawImage(str(path), self.x(x), self.y(y + h), w * PT_PER_MM, h * PT_PER_MM)

    def line(
        self,
        text: str,
        x: float,
        base: float,
        font: str,
        size_pt: float,
        color: str,
        align: str = "left",
        tracking: float = 0.0,
        outline: bool = False,
    ) -> None:
        """Una línea con su línea base en `base`; `x` es el borde (o el centro) según `align`.
        `outline`: además, con el trazo que haya puesto (cerco sobre un mapa)."""
        if not text:
            return
        runs, width = self.fonts.runs(font, text, tracking)
        x -= {"left": 0.0, "center": 0.5, "right": 1.0}[align] * width * size_pt * PT_MM
        self.c.setFillColor(color)
        for at, run in runs:
            t = self.c.beginText(self.x(x + at * size_pt * PT_MM), self.y(base))
            t.setFont(font, size_pt)
            t.setCharSpace(tracking * size_pt)
            t.setTextRenderMode(2 if outline else 0)  # como el espaciado, persiste entre textos
            t.textOut(run)
            self.c.drawText(t)

    def text(self, el: TextElement) -> None:
        ts, (x, y, w, h) = self.fonts.ts, el.rect
        font = self.fonts.name(el.font, el.weight)
        lines = el.text.split("\n")
        lh = el.size_pt * el.line_height * PT_MM
        top = y + {"top": 0.0, "middle": 0.5, "bottom": 1.0}[el.valign] * (h - lh * len(lines))
        base = top + ts.baseline(el.font, el.size_pt, el.line_height, el.weight)
        ax = x + {"left": 0.0, "center": 0.5, "right": 1.0}[el.align] * w
        for k, line in enumerate(lines):
            self.line(line, ax, base + k * lh, font, el.size_pt, el.color, el.align, el.tracking)

    def _path(self, lines, x0: float, y0: float, close: bool = False):
        """Trazado de PDF con unas líneas dadas en mm desde (x0, y0)."""
        p = self.c.beginPath()
        for line in lines:
            p.moveTo(self.x(x0 + line[0][0]), self.y(y0 + line[0][1]))
            for px, py in line[1:]:
                p.lineTo(self.x(x0 + px), self.y(y0 + py))
            if close:
                p.close()
        return p

    def map(self, el: MapElement, ink: str) -> None:
        ground = el.base.ground if el.base else el.land_fill if el.land else self.paper
        if el.base:
            self._city(el.base)
        if el.land:
            self._land(el)
        self._route(el)
        self._points(el, ground)
        self._labels(el, ground, ink)

    def _city(self, base: CityBase) -> None:
        """Plano de la ciudad: suelo, zonas y calles, recortado a su caja."""
        c, (x0, y0, w, h) = self.c, base.rect
        src = absolute(base.data)
        if not src.is_file():
            raise RenderError("Falta el plano de fondo de un mapa. Vuelve a crear la maqueta del álbum")
        box = (self.x(x0), self.y(y0 + h), w * PT_PER_MM, h * PT_PER_MM)
        c.saveState()
        clip = c.beginPath()
        clip.rect(*box)
        c.clipPath(clip, stroke=0, fill=0)
        c.setFillColor(base.ground)
        c.rect(*box, stroke=0, fill=1)
        c.setLineCap(1)
        c.setLineJoin(1)
        for la in read_json(src)["layers"]:
            path = self._path(la["paths"], x0, y0, close="fill" in la)
            if "fill" in la:
                c.setFillColor(la["fill"])
                c.drawPath(path, stroke=0, fill=1, fillMode=1)  # distinto de cero: los cuadros se solapan un poco
            else:
                c.setStrokeColor(la["stroke"])
                c.setLineWidth(la["width"] * PT_PER_MM)
                c.drawPath(path, stroke=1, fill=0)
        c.restoreState()

    def _land(self, el: MapElement) -> None:
        c = self.c
        c.saveState()
        path = self._path(el.land, *el.rect[:2], close=True)
        c.setFillColor(el.land_fill)
        c.setStrokeColor(el.land_stroke)
        c.setLineWidth(el.land_stroke_mm * PT_PER_MM)
        c.setLineJoin(1)
        c.drawPath(path, stroke=1, fill=1, fillMode=0)  # par-impar: un mar interior queda hueco
        c.restoreState()

    def _route(self, el: MapElement) -> None:
        c = self.c
        c.saveState()
        c.setStrokeColor(el.stroke)
        c.setLineWidth(el.stroke_mm * PT_PER_MM)
        c.setLineJoin(1)
        dashed = bool(el.dash_mm and el.dash_mm[0] > 0)
        c.setLineCap(0 if dashed else 1)
        if dashed:
            c.setDash([v * PT_PER_MM for v in el.dash_mm])
        for line in el.polylines:
            if len(line) >= 2:
                c.drawPath(self._path([line], *el.rect[:2]), stroke=1, fill=0)
        c.restoreState()

    def _points(self, el: MapElement, ground: str) -> None:
        c, (x0, y0, _, _) = self.c, el.rect
        for p in el.points:
            at = self.x(x0 + p.x), self.y(y0 + p.y)
            c.setFillColor(ground)
            c.circle(*at, (p.r + p.halo) * PT_PER_MM, stroke=0, fill=1)
            c.setFillColor(el.fill)
            c.circle(*at, p.r * PT_PER_MM, stroke=0, fill=1)

    def _labels(self, el: MapElement, ground: str, ink: str) -> None:
        """Rótulos, sobre un cerco del color del fondo si el mapa lo lleva."""
        c, (x0, y0, _, _) = self.c, el.rect
        for lb in el.labels:
            font = self.fonts.name(lb.font, lb.weight)
            align = {"start": "left", "middle": "center", "end": "right"}[lb.anchor]
            at = (lb.text, x0 + lb.x, y0 + lb.y, font, lb.size_pt)
            if el.halo_mm:
                c.saveState()
                c.setStrokeColor(ground)
                c.setLineWidth(2 * el.halo_mm * PT_PER_MM)
                c.setLineJoin(1)
                self.line(*at, ground, align, outline=True)
                c.restoreState()
            self.line(*at, lb.color or ink, align)
