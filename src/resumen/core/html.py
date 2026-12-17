"""Piezas comunes de las vistas HTML de depuración."""

from __future__ import annotations

import os
import re
from datetime import datetime
from importlib import resources
from pathlib import Path
from urllib.parse import quote

from .paths import absolute

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def css_number(x: float, nd: int = 3) -> str:
    """Número para CSS/SVG: punto decimal, sin ceros sobrantes ni notación científica."""
    s = f"{x:.{nd}f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def css_color(c: str | None, fallback: str) -> str:
    """Solo colores hex: lo demás (o un valor malicioso) cae al de reserva."""
    return c if c and _HEX.match(c) else fallback


def css_token(s: str) -> str:
    """Identificador seguro para clases y nombres de familia CSS."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", s) or "_"


def rel_url(target: str | Path, base: Path) -> str:
    """URL relativa (codificada) de un fichero del proyecto vista desde la carpeta del HTML."""
    rel = os.path.relpath(absolute(target), base).replace(os.sep, "/")
    return quote(rel)


def format_when(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return iso or ""


def read_asset(package: str, name: str) -> str:
    """CSS, JS o HTML de `assets/` del paquete que genera la vista."""
    return (resources.files(package) / "assets" / name).read_text(encoding="utf-8")
