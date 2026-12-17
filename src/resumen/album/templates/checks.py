"""Validación del catálogo: alineación, medianiles, sangrado y simetría."""

from __future__ import annotations

from resumen.album.geometry.spec import BookSpec, Rect, Side

from .definitions import TEMPLATES
from .model import EPS, Grid, Kind, Resolved, ResolvedSide, Slot, Template
from .resolution import page_span, resolve

GRID_STEP = 0.25  # resolución de la retícula: cuartos de módulo


def _lines(start: float, module: float, gutter: float, count: int) -> tuple[list[float], list[float]]:
    """Líneas de la retícula (a cuartos de módulo): donde empieza y donde acaba un bloque."""
    n = int(round(count / GRID_STEP))
    starts = [start + k * GRID_STEP * module for k in range(n + 1)]
    return starts, [s - gutter for s in starts]


def _on(v: float, lines: list[float]) -> bool:
    return any(abs(v - ln) < 1e-6 for ln in lines)


def _mirror(rect: Rect, spec: BookSpec) -> Rect:
    x, y, w, h = rect
    return (spec.width - x - w, y, w, h)


def _gap(a: Rect, b: Rect) -> tuple[float, float]:
    """Separación horizontal y vertical entre dos rectángulos (negativa si se proyectan juntos)."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (max(bx - (ax + aw), ax - (bx + bw)), max(by - (ay + ah), ay - (by + bh)))


def _inside(inner: Rect, outer: Rect) -> bool:
    x, y, w, h = inner
    X, Y, W, H = outer
    return x >= X - 1e-6 and y >= Y - 1e-6 and x + w <= X + W + 1e-6 and y + h <= Y + H + 1e-6


def _edge_ok(spec: BookSpec, sd_bleed: frozenset[str], grid: Grid, kind: Kind) -> list[str]:
    """Solo se sangra por un borde que toca la caja de contenido (o el lomo, en un pliego)."""
    col, row, cs, rs = grid
    probs = []
    if "top" in sd_bleed and abs(row) > EPS:
        probs.append("sangra por arriba sin empezar en la fila 0")
    if "bottom" in sd_bleed and abs(row + rs - spec.rows) > EPS:
        probs.append("sangra por abajo sin llegar a la última fila")
    if kind == "page":
        if "inner" in sd_bleed and abs(col) > EPS:
            probs.append("sangra por el lomo sin empezar en la columna 0")
        if "outer" in sd_bleed and abs(col + cs - spec.columns) > EPS:
            probs.append("sangra por fuera sin llegar a la última columna")
    else:
        lo, hi = col, col + cs
        if "outer" in sd_bleed and not (
            (lo < 0 and abs(lo + spec.columns) < EPS) or (hi > 0 and abs(hi - spec.columns) < EPS)
        ):
            probs.append("sangra por fuera sin llegar a la columna exterior")
        if "inner" in sd_bleed and not (abs(lo) < EPS or abs(hi) < EPS):
            probs.append("sangra por el lomo sin tocarlo")
    return probs


def _grid_lines(spec: BookSpec) -> tuple[list[float], list[float], list[float], list[float]]:
    """Líneas de la retícula de una página derecha: inicios y finales en x y en y."""
    cx, cy, _, _ = spec.content_box("right")
    g = spec.gutter
    xs, xe = _lines(cx, spec.col_width() + g, g, spec.columns)
    ys, ye = _lines(cy, spec.row_height() + g, g, spec.rows)
    return xs, xe, ys, ye


def _aligned(spec: BookSpec, inner: float | None, outer: float | None, top: float, bottom: float) -> list[str]:
    """Bordes (en coordenadas de una página derecha) en líneas de la retícula o en el sangrado.

    `inner`/`outer`: x del borde del lado del lomo / exterior (None = no se comprueba).
    """
    xs, xe, ys, ye = _grid_lines(spec)
    b, W, H = spec.bleed, spec.width, spec.height
    probs = []
    if inner is not None and not (_on(inner, xs) or abs(inner + b) < 1e-6):
        probs.append(f"borde interior fuera de la retícula ({inner:.2f})")
    if outer is not None and not (_on(outer, xe) or abs(outer - W - b) < 1e-6):
        probs.append(f"borde exterior fuera de la retícula ({outer:.2f})")
    if not (_on(top, ys) or abs(top + b) < 1e-6):
        probs.append(f"borde superior fuera de la retícula ({top:.2f})")
    if not (_on(bottom, ye) or abs(bottom - H - b) < 1e-6):
        probs.append(f"borde inferior fuera de la retícula ({bottom:.2f})")
    return probs


def _aligned_page(rect: Rect, spec: BookSpec, side: Side) -> list[str]:
    x, y, w, h = _mirror(rect, spec) if side == "left" else rect  # como en una derecha
    return _aligned(spec, x, x + w, y, y + h)


def _aligned_spread(rect: Rect, spec: BookSpec) -> list[str]:
    """Como `_aligned_page`, mirando cada borde vertical en la página donde cae."""
    x0, y, w, h = rect
    x1, W, b = x0 + w, spec.width, spec.bleed
    probs = []
    if x0 < W - b - 1e-6:  # borde izquierdo en la página izquierda: su lado exterior
        probs += _aligned(spec, None, W - x0, y, y + h)
    else:  # en la derecha: su lado del lomo
        probs += _aligned(spec, x0 - W, None, y, y + h)
    if x1 > W + b + 1e-6:  # borde derecho en la página derecha: exterior
        probs += [p for p in _aligned(spec, None, x1 - W, y, y + h) if "exterior" in p]
    else:  # en la izquierda: lado del lomo
        probs += [p for p in _aligned(spec, W - x1, None, y, y + h) if "interior" in p]
    return probs


def _content_ok(rect: Rect, spec: BookSpec, side: ResolvedSide, bleed: frozenset[str]) -> list[str]:
    """Los bordes que no sangran quedan dentro de la caja de contenido de la página donde caen."""
    x0, y, w, h = rect
    x1, W = x0 + w, spec.width
    _, cy, _, ch = spec.content_box("right")
    probs = []
    if "top" not in bleed and y < cy - 1e-6:
        probs.append("borde superior fuera de la caja de contenido")
    if "bottom" not in bleed and y + h > cy + ch + 1e-6:
        probs.append("borde inferior fuera de la caja de contenido")
    # cada borde vertical, en su página: (x en coordenadas de esa página, página, lado del borde)
    if side == "spread":
        left = (x0, "left") if x0 < W - spec.bleed - 1e-6 else (x0 - W, "right")
        right = (x1 - W, "right") if x1 > W + spec.bleed + 1e-6 else (x1, "left")
    else:
        left, right = (x0, side), (x1, side)
    for (x, ps), is_left in ((left, True), (right, False)):
        edge = "inner" if (ps == "right") == is_left else "outer"
        cx, _, cw, _ = spec.content_box(ps)  # type: ignore[arg-type]
        ok = x >= cx - 1e-6 if is_left else x <= cx + cw + 1e-6
        if edge not in bleed and not ok:
            probs.append(f"borde {edge} fuera de la caja de contenido")
    return probs


def _visible(s: Slot, spec: BookSpec, side: ResolvedSide) -> Rect:
    """El hueco recortado en x a las páginas que ocupa (en un pliego, el sangrado interior que
    pasa el lomo no cuenta: dos fotos a sangre que se juntan en el lomo no se solapan)."""
    if side != "spread":
        return s.rect
    x, y, w, h = s.rect
    lo, hi = page_span(spec, side, s.sides)
    lo = -spec.bleed if lo == 0.0 else lo  # el sangrado exterior sí es suyo
    hi = 2 * spec.width + spec.bleed if hi == 2 * spec.width else hi
    x0, x1 = max(x, lo), min(x + w, hi)
    return (x0, y, x1 - x0, h)


def _check_slots(t: Template, r: Resolved, spec: BookSpec) -> list[str]:
    side = r.side
    tw = spec.width * (2 if side == "spread" else 1)
    b, g = spec.bleed, spec.gutter
    bleed_box = (-b, -b, tw + 2 * b, spec.height + 2 * b)
    module = min(spec.col_width(), spec.row_height()) + g
    probs = []
    for i, s in enumerate(r.slots):
        tag = f"{t.id}[{side}] hueco {i}"
        if not _inside(s.rect, bleed_box):
            probs.append(f"{tag}: se sale del sangrado")
        if s.fit == "contain" and s.bleed:
            probs.append(f"{tag}: un paspartú no puede ir a sangre")
        aligned = _aligned_spread(s.rect, spec) if side == "spread" else _aligned_page(s.rect, spec, side)
        probs += [f"{tag}: {p}" for p in aligned + _content_ok(s.rect, spec, side, s.bleed)]
    vis = [_visible(s, spec, side) for s in r.slots]
    for i in range(len(r.slots)):
        for j in range(i + 1, len(r.slots)):
            dx, dy = _gap(vis[i], vis[j])
            if dx < -1e-6 and dy < -1e-6:
                probs.append(f"{t.id}[{side}]: huecos {i} y {j} se solapan")
                continue
            if not set(r.slots[i].sides) & set(r.slots[j].sides):
                continue  # en páginas distintas los separa el lomo, no la medianil
            gap = dx if dy < -1e-6 else dy if dx < -1e-6 else None  # solo si se enfrentan
            if gap is not None and not (abs(gap - g) < 1e-6 or gap >= g + module - 1e-6):
                probs.append(f"{t.id}[{side}]: huecos {i} y {j} a {gap:.2f} mm (ni medianil ni aire)")
    return probs


def _check_texts(t: Template, r: Resolved, spec: BookSpec) -> list[str]:
    """Áreas, cabecera y pie: dentro de la zona segura y separados de las fotos."""
    side, g = r.side, spec.gutter
    page_sides: tuple[Side, ...] = ("left", "right") if side == "spread" else (side,)  # type: ignore[assignment]
    probs = []
    names = list(r.areas)
    for k, n in enumerate(names):
        a = r.areas[n]
        boxes = [(spec.to_page(a, ps), ps) for ps in page_sides] if side == "spread" else [(a, side)]
        if not any(_inside(bx, spec.safe_box(ps)) for bx, ps in boxes):  # type: ignore[arg-type]
            probs.append(f"{t.id}[{side}]: área {n} fuera de la zona segura")
        for i, s in enumerate(r.slots):
            if max(_gap(a, s.rect)) < g - 1e-6:
                probs.append(f"{t.id}[{side}]: área {n} toca el hueco {i}")
        for m in names[k + 1 :]:
            if max(_gap(a, r.areas[m])) < -1e-6:
                probs.append(f"{t.id}[{side}]: áreas {n} y {m} se solapan")
    for what, flag, boxes in (("cabecera", t.header, r.headers), ("pie", t.footer, r.footers)):
        if flag and not boxes:
            probs.append(f"{t.id}[{side}]: pide {what} pero no hay sitio")
        if not flag and boxes:
            probs.append(f"{t.id}[{side}]: {what} sin pedirla")
        for ps, box in boxes.items():
            if ps not in page_sides:
                probs.append(f"{t.id}[{side}]: {what} en una página ajena ({ps})")
                continue
            if not _inside(box, spec.safe_box(ps)):  # type: ignore[arg-type]
                probs.append(f"{t.id}[{side}]: {what} fuera de la zona segura")
            others = [s.rect for s in r.slots] + list(r.areas.values())
            for i, rect in enumerate(others):
                if side == "spread":
                    rect = spec.to_page(rect, ps)  # type: ignore[arg-type]
                if max(_gap(box, rect)) < g / 2 - 1e-6:
                    probs.append(f"{t.id}[{side}]: {what} toca el elemento {i}")
    return probs


def _check_symmetry(t: Template, spec: BookSpec) -> list[str]:
    """La página izquierda es el reflejo exacto de la derecha respecto al lomo."""
    right, left = resolve(t, spec, "right"), resolve(t, spec, "left")
    pairs = [(a.rect, b.rect) for a, b in zip(right.slots, left.slots)]
    pairs += [(right.areas[n], left.areas.get(n)) for n in right.areas]
    pairs += [(right.header, left.header), (right.footer, left.footer)]
    for a, b in pairs:
        if (a is None) != (b is None) or (
            a is not None and b is not None and any(abs(u - v) > 1e-6 for u, v in zip(_mirror(a, spec), b))
        ):
            return [f"{t.id}: la izquierda no es el reflejo de la derecha"]
    return []


def check_template(t: Template, spec: BookSpec) -> list[str]:
    """Invariantes de diseño de una maqueta en un formato; devuelve los problemas (vacío = bien).

    Dentro del sangrado; lo que no sangra, dentro de la caja de contenido; bordes en la
    retícula; sin solapes; vecinos a una medianil exacta o a más de un módulo; solo se sangra
    por bordes que tocan la caja; áreas, cabecera y pie dentro de la zona segura y lejos de
    las fotos; la izquierda, reflejo de la derecha.
    """
    probs: list[str] = []
    lo = -spec.columns if t.kind == "spread" else 0
    for sd in t.slots:
        col, row, cs, rs = sd.grid
        if col < lo - EPS or col + cs > spec.columns + EPS or row < -EPS or row + rs > spec.rows + EPS:
            probs.append(f"{t.id}: hueco {sd.grid} fuera de la retícula")
        probs += [f"{t.id}: {p}" for p in _edge_ok(spec, sd.bleed, sd.grid, t.kind)]
    sides: tuple[ResolvedSide, ...] = ("spread",) if t.kind == "spread" else ("right", "left")
    for side in sides:
        try:
            r = resolve(t, spec, side)
        except ValueError as e:  # p. ej. un cuarto de módulo sin ancho en este formato
            return probs + [str(e)]
        probs += _check_slots(t, r, spec) + _check_texts(t, r, spec)
    if t.kind == "page":
        probs += _check_symmetry(t, spec)
    return probs


def check_catalog(spec: BookSpec) -> list[str]:
    """`check_template` para toda la biblioteca en un formato."""
    return [p for t in TEMPLATES for p in check_template(t, spec)]
