"""Comprobaciones de diseño sobre la maqueta: geometría, sangrado y recortes."""

from __future__ import annotations

import math

from resumen.album.geometry.framing import quad_aspect
from resumen.album.geometry.spec import BookSpec, Margins, Side
from resumen.core.text import fmt_decimal

from .models import Album, MapElement, PhotoElement, Spread, TextElement

GEOM_TOL_MM = 0.05  # holgura de las comprobaciones geométricas
ASPECT_TOL = 0.01  # |log(aspecto recorte / aspecto hueco)| tolerado (1 %)


def pages_label(pages: tuple[int | None, int | None] | list[int]) -> str:
    ps = [p for p in pages if p is not None]
    if not ps:
        return "sin páginas"
    return f"pág. {ps[0]}" if len(ps) == 1 else f"págs. {ps[0]}–{ps[-1]}"


def spec_of(album: Album) -> BookSpec:
    """BookSpec equivalente al formato guardado en album.json (para zonas y retícula)."""
    f = album.format
    return BookSpec(
        name=f.name,
        width=f.width_mm,
        height=f.height_mm,
        bleed=f.bleed_mm,
        safe=f.safe_mm,
        fold=f.fold_mm,
        dpi_target=f.dpi_target,
        dpi_min=f.dpi_min,
        gutter=f.gutter_mm,
        margins=Margins(top=f.margins.top, bottom=f.margins.bottom, outer=f.margins.outer, inner=f.margins.inner),
        columns=f.columns,
        rows=f.rows,
        pages=album.pages,
        scale=min(f.width_mm, f.height_mm) / 300.0,
    )


def side_of(rect: tuple[float, float, float, float], spec: BookSpec) -> Side:
    """Página a la que pertenece una caja por su centro (más robusto que fiarse de `pages`)."""
    x, _, w, _ = rect
    return "left" if x + w / 2 < spec.width else "right"


def _covered_sides(rect: tuple[float, float, float, float], spec: BookSpec) -> tuple[bool, bool]:
    """(izquierda, derecha) que una caja ocupa de verdad: entrar en la otra página solo con el
    sangrado del lomo (una foto a sangre interior) no cuenta como ocuparla."""
    x, _, w, _ = rect
    t = GEOM_TOL_MM
    return x < spec.width - spec.bleed - t, x + w > spec.width + spec.bleed + t


def _crop_aspect(el: PhotoElement) -> float | None:
    """Aspecto (ancho/alto) en píxeles de la ventana de recorte, o None si no se puede saber."""
    _, _, cw, ch = el.crop
    if cw <= 0 or ch <= 0 or el.image.width <= 0 or el.image.height <= 0:
        return None
    if el.quad:
        return quad_aspect(el.quad, el.image.width, el.image.height)
    return (cw * el.image.width) / (ch * el.image.height)


def _label(el: PhotoElement | TextElement | MapElement) -> str:
    if isinstance(el, PhotoElement):
        return el.photo_id
    if isinstance(el, MapElement):
        return f"mapa {el.id}"
    t = " ".join(el.text.split())
    return f"texto «{t[:40]}{'…' if len(t) > 40 else ''}»"


def check_spread(spread: Spread, spec: BookSpec) -> list[str]:
    """Problemas geométricos de un pliego; los señalan la vista y las comprobaciones de imprenta.

    - Elementos cuyo `pages` no dice las páginas que ocupan (el PDF reparte por `pages`).
    - Fotos que se salen de la caja de sangrado del pliego.
    - Recortes cuyo aspecto no es el del hueco: la foto saldría deformada.
    - Textos y mapas fuera de la zona segura de su página (corte, pliegue).
    """
    out: list[str] = []
    w2, h, b, t = 2 * spec.width, spec.height, spec.bleed, GEOM_TOL_MM
    left, right = spread.pages
    for el in spread.elements:
        x, y, w, hh = el.rect
        cov_l, cov_r = _covered_sides(el.rect, spec)
        want = [p for p, c in ((left, cov_l), (right, cov_r)) if c]
        if None in want:
            out.append(f"{_label(el)}: cae en una página que no existe en este pliego")
        elif want and sorted(el.pages) != want:
            out.append(f"{_label(el)}: ocupa {pages_label(want)} pero dice {pages_label(sorted(el.pages))}")
        if isinstance(el, PhotoElement):
            if x < -b - t or y < -b - t or x + w > w2 + b + t or y + hh > h + b + t:
                out.append(f"{el.photo_id}: se sale del sangrado")
            for p in el.pieces():
                ca, (_, _, w, hh) = _crop_aspect(p), p.rect
                if ca and w > 0 and hh > 0 and abs(math.log(ca / (w / hh))) > ASPECT_TOL:
                    got, slot = fmt_decimal(ca, 2), fmt_decimal(w / hh, 2)
                    out.append(f"{el.photo_id}: recorte deformado (aspecto {got} en un hueco de {slot})")
        else:
            side = side_of(el.rect, spec)
            sx, sy, sw, sh = spec.to_spread(spec.safe_box(side), side)
            if x < sx - t or y < sy - t or x + w > sx + sw + t or y + hh > sy + sh + t:
                out.append(f"{_label(el)}: fuera de la zona segura")
    return out


def check_album(album: Album, spec: BookSpec) -> list[str]:
    """Problemas de conjunto: páginas que no cuadran con el libro y fotos repetidas."""
    out: list[str] = []
    got = [tuple(sp.pages) for sp in album.spreads]
    if got != spec.spreads():
        out.append(
            f"Los pliegos no cubren las {album.pages} páginas en orden "
            f"(se esperaban {len(spec.spreads())} pliegos, hay {len(got)})"
        )
    seen: dict[str, list[int]] = {}
    for sp in album.spreads:
        for el in sp.elements:
            if isinstance(el, PhotoElement):
                seen.setdefault(el.photo_id, []).append(sp.index)
    for pid, where in sorted(seen.items()):
        if len(where) > 1:
            out.append(f"{pid} aparece {len(where)} veces (pliegos {', '.join(map(str, where))})")
    return out
