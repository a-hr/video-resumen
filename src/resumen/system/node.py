"""Node y npm, que solo hacen falta para compilar la web."""

from __future__ import annotations

import re
import shutil

from resumen.core import paths
from resumen.core.tools import run_tool

FRONTEND = paths.WEB.parent


def version(text: str) -> tuple[int, ...]:
    """«v22.12.0» → (22, 12, 0)."""
    return tuple(int(n) for n in re.findall(r"\d+", text)[:3])


def needed() -> tuple[int, ...]:
    """La versión mínima, la de frontend/.nvmrc."""
    return version((FRONTEND / ".nvmrc").read_text(encoding="utf-8"))


def problem() -> str | None:
    """Por qué no se puede compilar la web en este equipo, o None si se puede."""
    node = shutil.which("node")
    if not node or not shutil.which("npm"):
        return "no está instalado"
    found, want = version(run_tool([node, "--version"]).stdout), needed()
    if found < want:
        return f"es la versión {'.'.join(map(str, found))} y hace falta la {'.'.join(map(str, want))} o posterior"
    return None
