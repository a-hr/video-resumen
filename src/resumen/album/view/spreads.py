"""Un pliego en HTML, con guías y avisos."""

from __future__ import annotations

from html import escape

from resumen.album.checks import check_spread, pages_label
from resumen.album.geometry.spec import BookSpec
from resumen.album.geometry.units import MM_PER_INCH
from resumen.album.models import Album, MapElement, PhotoElement, Spread, TextElement
from resumen.core.html import css_number, css_token
from resumen.core.text import fmt_decimal

from .elements import ViewContext, css_box, element_sides, map_html, photo_html, text_html

KIND_ES = {"title": "Título", "front": "Inicio", "opening": "Apertura", "body": "Cuerpo", "closing": "Cierre"}


def _visible_x(spread: Spread, spec: BookSpec) -> tuple[float, float]:
    """Tramo x del pliego que existe, con sangrado: las páginas sueltas se ven en su lado."""
    x0, x1 = _trim_x(spread, spec)
    return x0 - spec.bleed, x1 + spec.bleed


def _trim_x(spread: Spread, spec: BookSpec) -> tuple[float, float]:
    left, right = spread.pages
    w = spec.width
    if left is None and right is None:
        return 0.0, 2 * w
    return (0.0 if left is not None else w), (2 * w if right is not None else w)


def _guides(spread: Spread, spec: BookSpec, vis: tuple[float, float]) -> str:
    """Guías en un SVG por pliego (viewBox en mm de pliego); trazos de 1 px a cualquier zoom."""
    x0, x1 = vis
    b, W, H = spec.bleed, spec.width, spec.height
    pages = [(p, side) for p, side in zip(spread.pages, ("left", "right")) if p is not None]
    if not pages:
        pages = [(None, "left"), (None, "right")]

    def rect(r: tuple[float, float, float, float], extra: str = "") -> str:
        x, y, w, h = map(css_number, r)
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}"{extra}/>'

    trim = "".join(rect(spec.to_spread(spec.trim_box(), s)) for _, s in pages)
    safe = "".join(rect(spec.to_spread(spec.safe_box(s), s)) for _, s in pages)
    fx0, fx1 = max(W - spec.fold, x0 + b), min(W + spec.fold, x1 - b)
    fold = (
        rect((fx0, 0.0, fx1 - fx0, H), ' class="band"') if fx1 > fx0 else ""
    ) + f'<line x1="{css_number(W)}" y1="{css_number(-b)}" x2="{css_number(W)}" y2="{css_number(H + b)}"/>'
    grid = []
    for _, s in pages:
        grid.append(rect(spec.to_spread(spec.content_box(s), s), ' class="box"'))
        for c in range(spec.columns):
            grid.append(rect(spec.to_spread(spec.grid_rect(s, c, 0, 1, spec.rows), s), ' class="col"'))
        for r in range(spec.rows):
            grid.append(rect(spec.to_spread(spec.grid_rect(s, 0, r, spec.columns, 1), s), ' class="row"'))
    view = " ".join(map(css_number, (x0, -b, x1 - x0, H + 2 * b)))
    return (
        f'<svg class="el guides" style="{css_box(x0, -b, x1 - x0, H + 2 * b)}" viewBox="{view}" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<g class="grid">{"".join(grid)}</g><g class="fold">{fold}</g>'
        f'<g class="safe">{safe}</g><g class="trim">{trim}</g></svg>'
    )


def chapter_names(album: Album) -> dict[str, str]:
    """Nombre de cada capítulo sacado de su apertura (número romano · título)."""
    out: dict[str, str] = {}
    for sp in album.spreads:
        if not sp.chapter or sp.chapter in out:
            continue
        texts = {el.style: " ".join(el.text.split()) for el in sp.elements if isinstance(el, TextElement)}
        name = " · ".join(t for t in (texts.get("chapter_number"), texts.get("chapter_title")) if t)
        if name:
            out[sp.chapter] = name
    return out


def _spread_warnings(spread: Spread, ctx: ViewContext) -> list[str]:
    out = []
    f = ctx.album.format
    for el in spread.elements:
        if isinstance(el, PhotoElement):
            out += [f"{el.photo_id}: {w}" for w in el.warnings]
            if el.dpi < f.dpi_min:
                out.append(f"{el.photo_id}: {el.dpi:.0f} ppp (mínimo {f.dpi_min})")
            elif el.dpi < f.dpi_target:
                out.append(f"{el.photo_id}: {el.dpi:.0f} ppp (objetivo {f.dpi_target})")
    return out + check_spread(spread, ctx.spec)


def _photo_layers(el: PhotoElement, spread: Spread, ctx: ViewContext) -> tuple[str, str]:
    """(foto, marcas), sin asomar a la página de enfrente si la hay."""
    (left, right), spec = spread.pages, ctx.spec
    b, w = spec.bleed, spec.width
    on_left, on_right = sides = element_sides(el, spread, spec)
    clip_x = (
        -b if on_left else (w if left is not None else w - b),
        2 * w + b if on_right else (w if right is not None else w + b),
    )
    drawn = [photo_html(p, ctx, sides, clip_x, _trim_x(spread, spec)) for p in el.pieces()]
    return "".join(d[0] for d in drawn), "".join(d[1] for d in drawn)


def _stage(spread: Spread, ctx: ViewContext) -> str:
    """El pliego dibujado."""
    spec = ctx.spec
    x0, x1 = _visible_x(spread, spec)
    tx0, tx1 = _trim_x(spread, spec)
    layers, overlays = [], []
    for el in spread.elements:
        if isinstance(el, PhotoElement):
            photo, marks = _photo_layers(el, spread, ctx)
            layers.append(photo)
            overlays.append(marks)
        elif isinstance(el, TextElement):
            layers.append(text_html(el, ctx))
        elif isinstance(el, MapElement):
            layers.append(map_html(el, ctx))
    mask = f'<div class="el mask" style="{css_box(tx0, 0.0, tx1 - tx0, spec.height)}"></div>'
    return (
        f'<div class="stage"><div class="clip" style="--cx:{css_number(x0 + spec.bleed)};--cw:{css_number(x1 - x0)}">'
        f'<div class="o" style="--ox:{css_number(-x0)}">{"".join(layers)}{mask}'
        f"{_guides(spread, spec, (x0, x1))}{''.join(overlays)}</div></div></div>"
    )


def _feet(spread: Spread, spec: BookSpec) -> str:
    """Bajo cada página, su número y su maqueta; una maqueta de pliego, centrada bajo las dos."""
    templates = spread.templates

    def foot(x: float, w: float, label: str) -> str:
        return f'<span style="--x:{css_number(x + spec.bleed)};--w:{css_number(w)}">{escape(label)}</span>'

    if len(templates) == 1 and None not in spread.pages:
        return foot(0, 2 * spec.width, f"págs. {spread.pages[0]}–{spread.pages[1]} · {templates[0] or '—'}")
    out = ""
    for k, (page, side) in enumerate(zip(spread.pages, ("left", "right"))):
        if page is None:
            continue
        template = templates[0] if len(templates) == 1 else (templates[k] if k < len(templates) else None)
        out += foot(spec.page_x(side), spec.width, f"{page} · {template}" if template else f"{page}")
    return out


def spread_html(spread: Spread, ctx: ViewContext, chapters: dict[str, str]) -> tuple[str, str, int]:
    """(sección del pliego, enlace del índice, nº de avisos)."""
    warns = _spread_warnings(spread, ctx)
    kind = KIND_ES.get(spread.kind, spread.kind)
    chapter = chapters.get(spread.chapter or "", spread.chapter or "")
    scenes = "".join(
        f'<span class="tag sc" style="--c:{ctx.scene_color.get(s, "#555")}">{escape(s)}</span>' for s in spread.scenes
    )
    detail = "".join(
        f'<span class="tag">{escape(k)} <b>{fmt_decimal(v, 2)}</b></span>'
        for k, v in sorted(spread.cost_detail.items(), key=lambda kv: (-abs(kv[1]), kv[0]))
        if v
    )
    tpls = " | ".join(t or "—" for t in spread.templates) or "—"
    n_photos = sum(isinstance(el, PhotoElement) for el in spread.elements)
    meta = f"""<div class="meta">
  <div class="line"><span class="num">{spread.index}</span>\
<span class="kind k-{css_token(spread.kind)}">{escape(kind)}</span>
  <span>{pages_label(spread.pages)}</span>{f'<span class="chap">{escape(chapter)}</span>' if chapter else ""}
  <span class="mute">{n_photos} {"foto" if n_photos == 1 else "fotos"} · {escape(tpls)}</span>
  <span class="cost" title="Coste total del pliego">coste <b>{fmt_decimal(spread.cost, 2)}</b></span></div>
  {f'<div class="line tags">{scenes}{detail}</div>' if scenes or detail else ""}
  <ul class="warns">{"".join(f"<li>{escape(w)}</li>" for w in warns)}</ul>
</div>"""
    drawn = f'{_stage(spread, ctx)}<div class="pfoot">{_feet(spread, ctx.spec)}</div>'
    cls = f"spread k-{css_token(spread.kind)}" + (" warn" if warns else "")
    section = f'<section class="{cls}" id="s{spread.index}">{meta}{drawn}</section>'
    tip = (
        f"{kind} · {pages_label(spread.pages)}"
        + (f" · {chapter}" if chapter else "")
        + f" · coste {fmt_decimal(spread.cost, 2)}"
        + (f" · {len(warns)} avisos" if warns else "")
    )
    link = (
        f'<a href="#s{spread.index}" class="k-{css_token(spread.kind)}{" warn" if warns else ""}" '
        f'title="{escape(tip)}">{spread.index}</a>'
    )
    return section, link, len(warns)


def cover_html(album: Album, ctx: ViewContext) -> str:
    """La foto de la cubierta en una página derecha. Su tipografía y su marco los compone el PDF."""
    c = album.cover
    if c is None:
        return ""
    spec = ctx.spec
    b, W, H = spec.bleed, spec.width, spec.height
    _, _, cw, ch = c.crop
    rw, rh = W + 2 * b, H + 2 * b
    # Los del contrato; si no vienen (0), los de una página a sangre
    dpi = c.dpi or min(cw * c.image.width / rw, ch * c.image.height / rh) * MM_PER_INCH
    el = PhotoElement(
        id="cubierta",
        pages=[1],
        rect=(W - b, -b, rw, rh),
        photo_id=c.photo_id,
        image=c.image,
        crop=c.crop,
        quad=c.quad,
        bleed=["top", "bottom", "outer", "inner"],
        size="hero",
        role="cover",
        dpi=dpi,
        kept=cw * ch,
    )
    shell = Spread(index=0, kind="title", pages=(None, 1), templates=[None, None], elements=[el])
    sub = f" · {escape(c.subtitle)}" if c.subtitle else ""
    return f"""<section class="spread cover" id="cubierta"><div class="meta"><div class="line">
  <span class="num">·</span><span class="kind">Cubierta</span><span class="chap">{escape(c.title)}{sub}</span>
  <span class="mute">{escape(c.photo_id)} · {dpi:.0f} ppp · \
la tipografía de la cubierta se compone en el PDF</span></div></div>
  {_stage(shell, ctx)}<div class="pfoot"></div></section>"""
