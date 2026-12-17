"""Invariantes de un texto colocado en el libro."""

import pytest

from resumen.album.geometry.units import PT_MM
from resumen.album.models import TextElement


def inside(inner, outer, tol=0.02):
    x, y, w, h = inner
    X, Y, W, H = outer
    return x >= X - tol and y >= Y - tol and x + w <= X + W + tol and y + h <= Y + H + tol


def page_rect(spec, el):
    """rect del elemento en coordenadas de su página."""
    page = el["pages"][0]
    return spec.to_page(tuple(el["rect"]), spec.side(page))


def ink_rect(ts, spec, el):
    """Caja de la tinta real del texto (modelo de línea de CSS), coordenadas de página."""
    x, y, w, h = page_rect(spec, el)
    lh = el["size_pt"] * el["line_height"] * PT_MM
    base = ts.baseline(el["font"], el["size_pt"], el["line_height"], el["weight"])
    x0s, y0s, x1s, y1s = [], [], [], []
    for i, line in enumerate(el["text"].split("\n")):
        if not line.strip():
            continue
        lw = ts.measure(line, el["font"], el["size_pt"], el["weight"], el["tracking"])[0]
        lx = x if el["align"] == "left" else x + w - lw if el["align"] == "right" else x + (w - lw) / 2
        bx0, by0, bx1, by1 = ts.ink_box(line, el["font"], el["size_pt"], el["weight"], el["tracking"])
        by = y + i * lh + base
        x0s.append(lx + bx0)
        x1s.append(lx + bx1)
        y0s.append(by + by0)
        y1s.append(by + by1)
    return (min(x0s), min(y0s), max(x1s) - min(x0s), max(y1s) - min(y0s))


def check_text(ts, spec, el, area=None):
    """Invariantes de un TextElement: valida, cabe en su caja y su tinta en la zona segura."""
    TextElement(**el)
    page = el["pages"][0]
    rect = page_rect(spec, el)
    safe = spec.safe_box(spec.side(page))
    assert inside(rect, safe), (el["id"], rect, safe)
    if area is not None:
        assert inside(rect, area), (el["id"], rect, area)
    lines = el["text"].split("\n")
    lh = el["size_pt"] * el["line_height"] * PT_MM
    assert rect[3] == pytest.approx(len(lines) * lh, abs=0.01)
    for line in lines:
        assert ts.measure(line, el["font"], el["size_pt"], el["weight"], el["tracking"])[0] <= rect[2] + 0.01, line
    assert inside(ink_rect(ts, spec, el), safe, tol=0.05), el["id"]


def overlaps(a, b):
    return (
        a[0] < b[0] + b[2] - 1e-6
        and b[0] < a[0] + a[2] - 1e-6
        and a[1] < b[1] + b[3] - 1e-6
        and b[1] < a[1] + a[3] - 1e-6
    )
