"""Armazón HTML de las vistas."""

from __future__ import annotations

from string import Template

from resumen.core.html import read_asset


def fill_page(view: str, /, **parts: str) -> str:
    """`assets/<view>.html` con sus huecos `$…` rellenos (`css` es la de la propia vista)."""
    return Template(read_asset(__package__, f"{view}.html")).substitute(
        css=read_asset(__package__, f"{view}.css"), **parts
    )
