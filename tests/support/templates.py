"""Formatos y utilidades geométricas para probar las maquetas."""

from resumen.album.templates.definitions import catalog
from resumen.album.templates.resolution import resolve

from .book_text import FORMATS as FORMATS
from .book_text import spec_for

SQUARE = ["square30", "square20"]
TOL = 1e-6


def spec_of(fmt="square30"):
    return spec_for(fmt)


def resolved_all(spec):
    """(maqueta, lado, resuelta) para toda la biblioteca."""
    for t in catalog().values():
        for side in ("spread",) if t.kind == "spread" else ("right", "left"):
            yield t, side, resolve(t, spec, side)


def inside(a, b):
    return (
        a[0] >= b[0] - TOL
        and a[1] >= b[1] - TOL
        and a[0] + a[2] <= b[0] + b[2] + TOL
        and a[1] + a[3] <= b[1] + b[3] + TOL
    )


def close(a, b, tol=1e-6):
    return all(abs(u - v) <= tol for u, v in zip(a, b))
