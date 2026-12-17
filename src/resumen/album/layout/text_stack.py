"""Bloques de texto apilados en una caja."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from resumen.album.geometry.spec import BookSpec, Rect
from resumen.album.texts.typesetter import Align, Block, Typesetter, VAlign


def _intersect(a: Rect, b: Rect) -> Rect | None:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return (x0, y0, x1 - x0, y1 - y0) if x1 > x0 + 1e-6 and y1 > y0 + 1e-6 else None


def _union(rects: list[Rect]) -> Rect:
    x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
    x1, y1 = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
    return (x0, y0, x1 - x0, y1 - y0)


def _overlaps(a: Rect, b: Rect) -> bool:
    return _intersect(a, b) is not None


def safe_box(spec: BookSpec, page: int, rect: Rect | None) -> Rect | None:
    """La caja recortada a la zona segura de su página (coordenadas de página)."""
    return _intersect(rect, spec.safe_box(spec.side(page))) if rect else None


def element_id(page: int, role: str) -> str:
    return f"p{page:03d}-{role}"


@dataclass(frozen=True)
class Piece:
    """Un texto de una pila: rol (para el id), estilo, texto, espacio antes (mm) y si puede
    quitarse cuando no cabe todo."""

    role: str
    style: str
    text: str | None
    gap: float = 0.0
    optional: bool = False
    max_lines: int | None = None


def stack(ts: Typesetter, pieces: list[Piece], box: Rect, valign: VAlign) -> list[tuple[Piece, Block, Rect]]:
    """Apila textos en una columna (coordenadas de página) por líneas base.

    Cada `gap` va de la última línea base de un bloque a la altura de mayúsculas del
    siguiente. La tinta (acentos, descendentes) queda dentro de `box`. Si no cabe todo: fuera
    los opcionales (desde el final) y después se reduce todo poco a poco (`stack_shrink`).
    """
    pieces = [p for p in pieces if p.text and p.text.strip()]
    for shrink in ts.cfg["stack_shrink"]:
        active = list(pieces)
        while active:
            if placed := _stacked(ts, active, box, valign, shrink):
                return placed
            opt = [i for i, p in enumerate(active) if p.optional]
            if not opt:
                break
            active.pop(opt[-1])
    return []


def _stacked(
    ts: Typesetter, pieces: list[Piece], box: Rect, valign: VAlign, shrink: float
) -> list[tuple[Piece, Block, Rect]] | None:
    """Los textos apilados a esa escala, o None si no caben."""
    bx, by, bw, bh = box
    blocks: list[Block] = []
    ys: list[float] = []  # del borde de arriba de cada bloque, con el primero en 0
    for p in pieces:
        size = ts.size(p.style) * shrink if shrink < 1 else None
        b = ts.block(p.text, p.style, bw, bh, size_pt=size, max_lines=p.max_lines)
        if b is None:
            return None
        ys.append(ys[-1] + blocks[-1].last_baseline + p.gap * ts.scale - b.cap_top if blocks else 0.0)
        blocks.append(b)
    top = min(y + b.top for y, b in zip(ys, blocks))
    bottom = max(y + b.bottom for y, b in zip(ys, blocks))
    if bottom - top > bh + 1e-6:
        return None
    highest, lowest = by - top, by + bh - bottom
    if valign == "middle":  # centro óptico: entre la primera altura de mayúsculas y la última base
        first, last = ys[0] + blocks[0].cap_top, ys[-1] + blocks[-1].last_baseline
        off = min(max(by + bh / 2 - (first + last) / 2, highest), lowest)
    else:
        off = highest if valign == "top" else lowest
    return [(p, b, (bx, y + off, bw, b.height)) for p, b, y in zip(pieces, blocks, ys)]


def compose_text(
    ts: Typesetter,
    spec: BookSpec,
    page: int,
    pieces: list[Piece],
    areas: dict[str, Rect],
    names: Iterable[str],
    valign: VAlign,
    align: Align,
    avoid: Iterable[Rect] = (),
) -> list[dict]:
    """Pila de textos en la columna que forman las áreas `names` de la maqueta.

    La columna es la caja envolvente de esas áreas (recortada a la zona segura): la
    tipografía, y no la retícula, decide la distancia entre título y fechas. Si esa caja
    pisara otra área (el mapa), se usa solo la más grande de las de texto.
    """
    rects = [areas[n] for n in names if n in areas]
    if not rects:
        return []
    col = _union(rects)
    if any(_overlaps(col, r) for r in avoid):
        col = max(rects, key=lambda r: r[2] * r[3])
    col = safe_box(spec, page, col)
    if col is None:
        return []
    side = spec.side(page)
    return [
        ts.block_element(element_id(page, p.role), [page], spec.to_spread(rect, side), b, align)
        for p, b, rect in stack(ts, pieces, col, valign)
    ]


def outer_align(spec: BookSpec, page: int) -> Align:
    return "left" if spec.side(page) == "left" else "right"
