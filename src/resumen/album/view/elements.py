"""Fotos, textos y mapas de un pliego en HTML."""

from __future__ import annotations

from html import escape
from pathlib import Path

import numpy as np

from resumen.album.checks import GEOM_TOL_MM, side_of
from resumen.album.geometry.framing import homography
from resumen.album.geometry.spec import BookSpec
from resumen.album.geometry.units import PT_MM
from resumen.album.models import Album, MapElement, PhotoElement, Spread, TextElement
from resumen.core.html import css_color, css_number, css_token, rel_url
from resumen.core.paths import absolute
from resumen.core.text import fmt_decimal

from .fonts import ViewFont, css_weight, font_family

ROLE_ES = {"cover": "portada", "hero": "héroe", "closer": "cierre", "body": "cuerpo"}
SIZE_ES = {"hero": "héroe", "large": "grande", "medium": "mediana", "small": "pequeña"}
EDGE_ES = {"top": "arriba", "bottom": "abajo", "outer": "exterior", "inner": "interior"}
VALIGN_CSS = {"top": "flex-start", "middle": "center", "bottom": "flex-end"}
SCENE_COLORS = ["#0f766e", "#b45309", "#7c3aed", "#be123c", "#1d4ed8", "#4d7c0f", "#a21caf", "#0e7490"]


def css_box(x: float, y: float, w: float, h: float) -> str:
    """Variables de posición que `.el` convierte en px con `--mm`."""
    return f"--x:{css_number(x)};--y:{css_number(y)};--w:{css_number(w)};--h:{css_number(h)}"


def element_sides(el: PhotoElement | TextElement | MapElement, spread: Spread, spec: BookSpec) -> tuple[bool, bool]:
    """(izquierda, derecha) a las que pertenece un elemento según `pages`; si `pages` no nombra
    ninguna página del pliego, según su posición."""
    left, right = spread.pages
    on_left = left is not None and left in el.pages
    on_right = right is not None and right in el.pages
    if on_left or on_right:
        return on_left, on_right
    side = side_of(el.rect, spec)
    return side == "left", side == "right"


def cycle_color(k: int) -> str:
    """Un color para cada escena o capítulo; se repiten cuando se acaban."""
    return SCENE_COLORS[k % len(SCENE_COLORS)]


class ViewContext:
    """Lo común al dibujar: libro, fuentes, colores, carpeta base y colores de escena."""

    def __init__(self, album: Album, spec: BookSpec, fonts: dict[str, ViewFont], base: Path):
        self.album, self.spec, self.fonts, self.base = album, spec, fonts, base
        self.paper = css_color(album.style.paper, "#ffffff")
        self.ink = css_color(album.style.ink, "#23211e")
        self.muted = css_color(album.style.muted, "#8a847a")
        self.scene_color: dict[str, str] = {}
        for sp in album.spreads:
            for sc in [*sp.scenes, *(getattr(el, "scene", None) for el in sp.elements)]:
                if sc and sc not in self.scene_color:
                    self.scene_color[sc] = cycle_color(len(self.scene_color))

    def dpi_class(self, dpi: float) -> str:
        f = self.album.format
        return "bad" if dpi < f.dpi_min else "low" if dpi < f.dpi_target else ""


def photo_html(
    el: PhotoElement, ctx: ViewContext, sides: tuple[bool, bool], clip_x: tuple[float, float], trim: tuple[float, float]
) -> tuple[str, str]:
    """(capa de la foto, capa de marcas). La foto es un marco con overflow oculto del tamaño
    de `rect` y la imagen de trabajo escalada y desplazada para que la ventana `crop` lo llene.

    Cada página se imprime aparte: el sangrado interior de una foto de la derecha no debe
    pintar encima de la izquierda en la vista de pliego, así que se recorta a `clip_x` (el lomo,
    salvo que la foto sea de las dos páginas o la otra página no exista) con `clip-path`.
    """
    x, _, w, _ = el.rect
    cut_l, cut_r = max(0.0, clip_x[0] - x), max(0.0, x + w - clip_x[1])
    clip = (
        f";clip-path:inset(0 calc({css_number(cut_r)} * var(--mm)) 0 calc({css_number(cut_l)} * var(--mm)))"
        if cut_l > GEOM_TOL_MM or cut_r > GEOM_TOL_MM
        else ""
    )
    work, name = el.image.work, escape(el.photo_id)
    exists = bool(work) and absolute(work).is_file()
    src = escape(rel_url(work, ctx.base)) if work else ""
    layer = (
        f'<div class="el ph{"" if exists else " missing"}" style="{css_box(*el.rect)}{clip}" data-id="{name}">'
        f'<img src="{src}" alt="{name}" loading="lazy" decoding="async"{_window(el)}></div>'
    )
    warnings = [*el.warnings] + ([] if exists else ["no encuentro la imagen de trabajo"])
    return layer, _marks(el, ctx, sides, trim, src, warnings)


def _window(el: PhotoElement) -> str:
    """Atributos de la imagen para que se vea solo su ventana de recorte."""
    cx, cy, cw, ch = el.crop
    if cw <= 0 or ch <= 0:
        cx, cy, cw, ch = 0.0, 0.0, 1.0, 1.0
    size = f"width:{css_number(100 / cw, 4)}%;height:{css_number(100 / ch, 4)}%"
    if not el.quad:
        return f' style="{size};left:{css_number(-100 * cx / cw, 4)}%;top:{css_number(-100 * cy / ch, 4)}%"'
    # Girada: la coloca el script (`warp`), que sabe los píxeles
    to_frame = np.linalg.inv(homography(el.quad))
    matrix = ",".join(f"{v:.8g}" for v in (to_frame / to_frame[2, 2]).ravel())
    return f' data-h="{matrix}" style="{size};left:0;top:0;transform-origin:0 0"'


def _marks(
    el: PhotoElement,
    ctx: ViewContext,
    sides: tuple[bool, bool],
    trim: tuple[float, float],
    src: str,
    warnings: list[str],
) -> str:
    """Enlace con las etiquetas y el resumen, sobre la parte visible (dentro del corte de sus páginas): a
    sangre, la esquina del marco cae en el sangrado y no se vería."""
    (x, y, w, h), spec = el.rect, ctx.spec
    x0, y0 = max(x, trim[0], 0.0 if sides[0] else spec.width), max(y, 0.0)
    x1, y1 = min(x + w, trim[1], 2 * spec.width if sides[1] else spec.width), min(y + h, spec.height)
    if x1 <= x0 or y1 <= y0:
        return ""
    badges = []
    if dpi_class := ctx.dpi_class(el.dpi):
        badges.append(f'<span class="b {dpi_class}">{el.dpi:.0f} ppp</span>')
    if warnings:
        badges.append(f'<span class="b warn">⚠ {len(warnings)}</span>')
    if el.role != "body":
        badges.append(f'<span class="b role">{escape(ROLE_ES.get(el.role, el.role))}</span>')
    if el.scene:
        color = ctx.scene_color.get(el.scene, "#555")
        badges.append(f'<span class="b sc" style="--c:{color}">{escape(el.scene)}</span>')
    href = f' href="{src}" target="_blank" rel="noopener"' if src else ""
    return (
        f'<a class="el ov"{href} style="{css_box(x0, y0, x1 - x0, y1 - y0)}" title="{escape(_tip(el, warnings))}">'
        f'<span class="bs">{"".join(badges)}</span></a>'
    )


def _tip(el: PhotoElement, warnings: list[str]) -> str:
    edges = ", ".join(EDGE_ES.get(b, b) for b in el.bleed) or "no"
    _, _, w, h = el.rect
    lines = [
        el.photo_id,
        f"escena {el.scene}" if el.scene else "",
        f"{SIZE_ES.get(el.size, el.size)} · {ROLE_ES.get(el.role, el.role)} · {el.fit} · a sangre: {edges}",
        f"{el.dpi:.0f} ppp · se ve el {100 * el.kept:.0f} % de la foto",
        f"hueco {fmt_decimal(w, 1)} × {fmt_decimal(h, 1)} mm · recorte "
        + ", ".join(fmt_decimal(v, 3) for v in el.crop),
        *(f"⚠ {w}" for w in warnings),
    ]
    return "\n".join(filter(None, lines))


def text_html(el: TextElement, ctx: ViewContext) -> str:
    """Caja de texto: una línea por cada salto (las parte el maquetador, el navegador no)."""
    font = ctx.fonts.get(el.font)
    css = [
        css_box(*el.rect),
        f"font-family:{font_family(el.font, ctx.fonts)}",
        f"font-size:calc({css_number(el.size_pt * PT_MM, 4)} * var(--mm))",
        f"line-height:{css_number(el.line_height, 3)}",
        f"letter-spacing:{css_number(el.tracking, 4)}em",
        f"--tr:{css_number(el.tracking, 4)}",
        f"text-align:{el.align}",
        f"justify-content:{VALIGN_CSS.get(el.valign, 'flex-start')}",
        f"color:{css_color(el.color, ctx.ink)}",
    ]
    if (weight := css_weight(el.weight, font)) is not None:
        css.append(f"font-weight:{weight}")
    lines = "".join(
        f'<div class="ln"><span>{escape(line) if line else "&#8203;"}</span></div>' for line in el.text.split("\n")
    )
    return (
        f'<div class="el tx st-{css_token(el.style)}" style="{escape(";".join(css))}" '
        f'title="{escape(el.style)} · {escape(el.font)} {css_number(el.size_pt, 2)} pt">{lines}</div>'
    )


def map_html(el: MapElement, ctx: ViewContext) -> str:
    """Mapa como SVG con viewBox en mm del propio rectángulo (la geometría es relativa a él)."""
    ground = ctx.paper  # lo que hay detrás de la ruta: el cerco de puntos y rótulos
    parts = []
    if el.base:
        ground = css_color(el.base.ground, ctx.paper)
        parts.append(_city_svg(el, ctx))
    if el.land:
        ground = css_color(el.land_fill, ctx.paper)
        parts.append(_land_svg(el, ctx, ground))
    parts += [_route_svg(el, ctx), _points_svg(el, ctx, ground), _labels_svg(el, ctx, ground)]
    _, _, w, h = el.rect
    return (
        f'<svg class="el mp" style="{css_box(*el.rect)}" viewBox="0 0 {css_number(w)} {css_number(h)}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Mapa">{"".join(parts)}</svg>'
    )


def _own_page(el: MapElement, spec: BookSpec) -> tuple[float, float]:
    """Tramo x (pliego) que puede pintar un mapa: su página con el sangrado de fuera. El del lomo no
    debe asomar en la de enfrente."""
    if el.pages[0] % 2:
        return spec.width, 2 * spec.width + spec.bleed
    return -spec.bleed, spec.width


def _city_svg(el: MapElement, ctx: ViewContext) -> str:
    (x, y, _, _), (bx, by, bw, bh) = el.rect, el.base.rect
    page = _own_page(el, ctx.spec)
    lo, hi = max(bx, page[0]), min(bx + bw, page[1])
    size = f'width="{css_number(hi - lo)}" height="{css_number(bh)}"'
    url = escape(rel_url(el.base.svg, ctx.base))
    return (
        f'<svg x="{css_number(lo - x)}" y="{css_number(by - y)}" {size} '
        f'viewBox="{css_number(lo - bx)} 0 {css_number(hi - lo)} {css_number(bh)}">'
        f'<image href="{url}" width="{css_number(bw)}" height="{css_number(bh)}"/></svg>'
    )


def _land_svg(el: MapElement, ctx: ViewContext, fill: str) -> str:
    (x, y, _, _), (lo, hi), b = el.rect, _own_page(el, ctx.spec), ctx.spec.bleed
    d = "".join("M" + "L".join(f"{css_number(px)} {css_number(py)}" for px, py in ring) + "Z" for ring in el.land)
    clip = f"land-{css_token(el.id)}"
    return (
        f'<clipPath id="{clip}"><rect x="{css_number(lo - x)}" y="{css_number(-y - b)}" '
        f'width="{css_number(hi - lo)}" height="{css_number(ctx.spec.height + 2 * b)}"/></clipPath>'
        f'<path clip-path="url(#{clip})" d="{d}" fill="{fill}" stroke="{css_color(el.land_stroke, fill)}" '
        f'fill-rule="evenodd" stroke-width="{css_number(el.land_stroke_mm)}" stroke-linejoin="round"/>'
    )


def _route_svg(el: MapElement, ctx: ViewContext) -> str:
    stroke = css_color(el.stroke, ctx.muted)
    # Discontinua con extremos rectos: con «round» cada trazo crece medio grosor por cada lado
    # (1,2 + 0,35 mm de trazo y 1,0 − 0,35 de hueco) y la ruta se vería más densa de lo que
    # dice album.json (y de lo que pintará el PDF con el remate por defecto)
    dashed = bool(el.dash_mm and el.dash_mm[0] > 0)
    dash = f' stroke-dasharray="{css_number(el.dash_mm[0])} {css_number(el.dash_mm[1])}"' if dashed else ""
    return "".join(
        f'<polyline points="{" ".join(f"{css_number(px)},{css_number(py)}" for px, py in line)}" fill="none" '
        f'stroke="{stroke}" stroke-width="{css_number(el.stroke_mm)}"{dash} '
        f'stroke-linecap="{"butt" if dashed else "round"}" stroke-linejoin="round"/>'
        for line in el.polylines
        if len(line) >= 2
    )


def _points_svg(el: MapElement, ctx: ViewContext, ground: str) -> str:
    """El cerco separa el punto de una ruta que pase cerca. Va por debajo del relleno (paint-order):
    centrado en el borde se comía medio grosor del punto."""
    fill, emphasis = css_color(el.fill, ctx.ink), ' class="em"'
    return "".join(
        f'<circle cx="{css_number(p.x)}" cy="{css_number(p.y)}" r="{css_number(p.r)}" fill="{fill}" '
        f'stroke="{ground}" stroke-width="{css_number(2 * p.halo)}" paint-order="stroke"{emphasis * p.emphasis}/>'
        for p in el.points
    )


def _labels_svg(el: MapElement, ctx: ViewContext, ground: str) -> str:
    around = (
        f' stroke="{ground}" stroke-width="{css_number(2 * el.halo_mm)}" stroke-linejoin="round" paint-order="stroke"'
        if el.halo_mm
        else ""
    )
    out = ""
    for lb in el.labels:
        w = css_weight(lb.weight, ctx.fonts.get(lb.font))
        weight = f' font-weight="{w}"' if w is not None else ""
        out += (
            f'<text x="{css_number(lb.x)}" y="{css_number(lb.y)}" text-anchor="{lb.anchor}" '
            f'font-size="{css_number(lb.size_pt * PT_MM, 4)}" fill="{css_color(lb.color, ctx.ink)}"{weight}{around} '
            f'style="font-family:{escape(font_family(lb.font, ctx.fonts))}">{escape(lb.text)}</text>'
        )
    return out
