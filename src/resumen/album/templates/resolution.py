"""De la retícula a milímetros: huecos, franjas y zonas de texto."""

from __future__ import annotations

import math
from functools import lru_cache
from typing import Literal

from resumen.album.geometry.spec import BookSpec, Rect, Side

from .model import EPS, FrozenDict, Grid, Kind, Resolved, ResolvedSide, Slot, SlotDef, Template

HEADER_MIN_COLS = 3  # una cabecera o un pie necesita al menos este ancho libre (módulos)


def _spread_grid_rect(spec: BookSpec, col: float, row: float, cs: float, rs: float) -> Rect:
    """Rectángulo (coordenadas de pliego) de un bloque con `col` con signo desde el lomo."""
    c0, c1 = col, col + cs
    W = spec.width
    if c0 >= 0:
        x, y, w, h = spec.grid_rect("right", c0, row, cs, rs)
        return (x + W, y, w, h)
    if c1 <= 0:
        return spec.grid_rect("left", -c1, row, cs, rs)
    xl, y, _, h = spec.grid_rect("left", 0, row, -c0, rs)
    xr, _, wr, _ = spec.grid_rect("right", 0, row, c1, rs)
    return (xl, y, W + xr + wr - xl, h)


def _spread_bleed(spec: BookSpec, rect: Rect, col: float, cs: float, edges: frozenset[str]) -> Rect:
    """Sangrado de un hueco de pliego.

    Un borde vertical sangra por «outer» si está en la columna exterior de su página (±12) y
    por «inner» si está en el lomo (0); un hueco que cruza el lomo puede sangrar por un lado
    exterior y acabar en la retícula por el otro.
    """
    x, y, w, h = rect
    x0, y0, x1, y1 = x, y, x + w, y + h
    W, H, b, n = spec.width, spec.height, spec.bleed, spec.columns
    c0, c1 = col, col + cs
    if "top" in edges:
        y0 = -b
    if "bottom" in edges:
        y1 = H + b
    if "outer" in edges and abs(c0 + n) < EPS:
        x0 = -b
    if "inner" in edges and abs(c0) < EPS:
        x0 = W - b
    if "outer" in edges and abs(c1 - n) < EPS:
        x1 = 2 * W + b
    if "inner" in edges and abs(c1) < EPS:
        x1 = W + b
    return (x0, y0, x1 - x0, y1 - y0)


def slot_rect(spec: BookSpec, kind: Kind, side: ResolvedSide, sd: SlotDef) -> Rect:
    """Rectángulo en mm de un hueco (con su sangrado)."""
    col, row, cs, rs = sd.grid
    if kind == "spread":
        return _spread_bleed(spec, _spread_grid_rect(spec, col, row, cs, rs), col, cs, sd.bleed)
    r = spec.grid_rect(side, col, row, cs, rs)  # type: ignore[arg-type]
    return spec.extend_to_bleed(r, side, sd.bleed) if sd.bleed else r  # type: ignore[arg-type]


def area_rect(spec: BookSpec, kind: Kind, side: ResolvedSide, grid: Grid) -> Rect:
    """Rectángulo en mm de un área de texto o mapa."""
    if kind == "spread":
        return _spread_grid_rect(spec, *grid)
    return spec.grid_rect(side, *grid)  # type: ignore[arg-type]


def band_of(rect: Rect, spec: BookSpec, side: ResolvedSide) -> tuple[float, float] | None:
    """Tramo x normalizado del rectángulo que cae en la zona del pliegue (o más allá del lomo).

    En una página es todo lo que queda a menos de `fold` del lomo, incluido el sangrado
    interior; en un pliego, la franja [W − fold, W + fold] alrededor del lomo.
    """
    x, _, w, _ = rect
    W, f = spec.width, spec.fold
    if side == "right":
        lo, hi = -math.inf, f
    elif side == "left":
        lo, hi = W - f, math.inf
    else:
        lo, hi = W - f, W + f
    a, b = max(x, lo), min(x + w, hi)
    if b - a <= EPS or w <= 0:
        return None
    return ((a - x) / w, (b - x) / w)


def _face_box(rect: Rect, spec: BookSpec, side: ResolvedSide) -> Rect:
    x, y, w, h = rect
    s = spec.safe
    tw = spec.width * (2 if side == "spread" else 1)
    x0, x1 = max(x, s), min(x + w, tw - s)
    y0, y1 = max(y, s), min(y + h, spec.height - s)
    if x1 - x0 <= EPS or y1 - y0 <= EPS:
        return (0.0, 0.0, 0.0, 0.0)
    return ((x0 - x) / w, (y0 - y) / h, (x1 - x0) / w, (y1 - y0) / h)


def page_span(spec: BookSpec, side: ResolvedSide, sides: tuple[Side, ...]) -> tuple[float, float]:
    """Tramo x del corte de las páginas del hueco (en un pliego, solo las que ocupa: el
    sangrado interior que pasa el lomo no se ve en la otra página)."""
    W = spec.width
    if side != "spread":
        return (0.0, W)
    return (0.0 if "left" in sides else W, 2 * W if "right" in sides else W)


def _trim_fraction(rect: Rect, spec: BookSpec, side: ResolvedSide, sides: tuple[Side, ...]) -> float:
    x, y, w, h = rect
    lo, hi = page_span(spec, side, sides)
    tw = spec.width * (2 if side == "spread" else 1)
    cw = max(0.0, min(x + w, hi) - max(x, lo))
    ch = max(0.0, min(y + h, spec.height) - max(y, 0.0))
    return cw * ch / (tw * spec.height)


def _slot_sides(kind: Kind, side: ResolvedSide, sd: SlotDef) -> tuple[Side, ...]:
    if kind == "page":
        return (side,)  # type: ignore[return-value]
    col, _, cs, _ = sd.grid
    return tuple(s for s, on in (("left", col < 0), ("right", col + cs > 0)) if on)  # type: ignore[misc]


def text_band(spec: BookSpec, side: Side, where: Literal["header", "footer"]) -> tuple[float, float]:
    """Franja vertical (y0, y1) de la cabecera o del pie: entre la zona segura y la caja de
    contenido, a media medianil de esta. Igual en todas las páginas: los textos corridos se
    leen como un sistema."""
    _, cy, _, ch = spec.content_box(side)
    _, sy, _, sh = spec.safe_box(side)
    c = spec.gutter / 2
    return (sy, cy - c) if where == "header" else (cy + ch + c, sy + sh)


def _free_box(spec: BookSpec, side: Side, blockers: list[Rect], where: Literal["header", "footer"]) -> Rect | None:
    """La caja libre más ancha de la franja de cabecera/pie, sin acercarse a menos de media
    medianil de ningún hueco (los que sangran por ese margen la cortan)."""
    y0, y1 = text_band(spec, side, where)
    if y1 - y0 <= EPS:
        return None
    cx, _, cw, _ = spec.content_box(side)
    sx, _, sw, _ = spec.safe_box(side)
    c = spec.gutter / 2
    free = [(max(cx, sx), min(cx + cw, sx + sw))]
    for bx, by, bw, bh in blockers:
        if by < y1 + c - EPS and by + bh > y0 - c + EPS:
            cut0, cut1 = bx - c, bx + bw + c
            free = [seg for a, b in free for seg in ((a, min(b, cut0)), (max(a, cut1), b)) if seg[1] - seg[0] > EPS]
    min_w = spec.grid_rect("right", 0, 0, HEADER_MIN_COLS, 1)[2]
    free = [(a, b) for a, b in free if b - a >= min_w - EPS]
    if not free:
        return None
    outer_first = 1 if side == "right" else -1  # a igual ancho, la del lado exterior
    a, b = max(free, key=lambda s: (round(s[1] - s[0], 6), outer_first * s[0]))
    return (a, y0, b - a, y1 - y0)


@lru_cache(maxsize=1024)
def resolve(t: Template, spec: BookSpec, side: ResolvedSide) -> Resolved:
    """Resuelve una maqueta a mm para un lado ("left"/"right") o para el pliego ("spread").

    Cacheada: la paginación la pide miles de veces con las mismas (maqueta, formato, lado).
    """
    if (t.kind == "spread") != (side == "spread"):
        raise ValueError(f"La maqueta {t.id} es de {t.kind} y se pidió para «{side}»")
    if t.kind == "page" and side not in ("left", "right"):
        raise ValueError(f"Lado desconocido: {side}")
    slots = []
    for sd in t.slots:
        r = slot_rect(spec, t.kind, side, sd)
        if r[2] <= EPS or r[3] <= EPS:
            raise ValueError(f"La maqueta {t.id} tiene un hueco sin tamaño en {spec.name}: {sd.grid}")
        sides = _slot_sides(t.kind, side, sd)
        slots.append(
            Slot(
                rect=r,
                aspect=r[2] / r[3],
                fit=sd.fit,
                align=sd.align,
                size=sd.size,
                bleed=sd.bleed,
                area=_trim_fraction(r, spec, side, sides),
                band=band_of(r, spec, side),
                face_box=_face_box(r, spec, side),
                sides=sides,
            )
        )
    areas = {name: area_rect(spec, t.kind, side, g) for name, g in t.areas.items()}
    page_sides: tuple[Side, ...] = ("left", "right") if side == "spread" else (side,)  # type: ignore[assignment]
    headers: dict[str, Rect] = {}
    footers: dict[str, Rect] = {}
    for ps in page_sides:
        blockers = [s.rect for s in slots] + list(areas.values())
        if side == "spread":
            blockers = [spec.to_page(r, ps) for r in blockers]
        for flag, where, out in ((t.header, "header", headers), (t.footer, "footer", footers)):
            if flag and (box := _free_box(spec, ps, blockers, where)) is not None:  # type: ignore[arg-type]
                out[ps] = box
    return Resolved(
        template=t,
        side=side,
        slots=tuple(slots),
        areas=FrozenDict(areas),
        headers=FrozenDict(headers),
        footers=FrozenDict(footers),
    )


def fit_contain(
    box: Rect, aspect: float, align: str = "center", side: ResolvedSide = "right", *, spine_x: float | None = None
) -> Rect:
    """Marco del aspecto de la foto, lo más grande posible dentro de la caja (paspartú).

    `align`: center | top | bottom (centrada en horizontal) | inner | outer (centrada en
    vertical, pegada al lomo o al exterior). En un pliego, «inner» es hacia `spine_x`
    (si no se da, o si la caja está centrada en el lomo, se centra).
    """
    if aspect <= 0:
        raise ValueError(f"Aspecto no válido: {aspect}")
    x, y, w, h = box
    if aspect >= w / h:
        fw, fh = w, w / aspect
    else:
        fw, fh = h * aspect, h
    dx, dy = w - fw, h - fh
    fx, fy = x + dx / 2, y + dy / 2
    if align == "top":
        fy = y
    elif align == "bottom":
        fy = y + dy
    elif align in ("inner", "outer"):
        if side != "spread":
            inner_left = side == "right"  # en una derecha el lomo queda a la izquierda
        elif spine_x is not None and abs(x + w / 2 - spine_x) > EPS:
            inner_left = x + w / 2 > spine_x
        else:  # sin lomo de referencia o caja simétrica
            return (fx, fy, fw, fh)
        to_left = inner_left == (align == "inner")
        fx = x if to_left else x + dx
    elif align != "center":
        raise ValueError(f"Alineación desconocida: {align}")
    return (fx, fy, fw, fh)
