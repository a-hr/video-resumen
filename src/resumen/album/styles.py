"""Estilos del álbum: retoques sobre la sección `album` de config.yaml (puro).

Cada entrada de `album.styles` repite la forma de `album` y solo trae lo que cambia
(tipografía, márgenes, si las fotos grandes van a sangre…). El elegido por el usuario se
guarda con sus ediciones (`Edits.style`); si no ha elegido, manda `album.default_style`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from resumen.core.config import merge

ALLOWED = ("style", "grid", "layout", "paginate", "maps", "texts", "render")
"""Secciones que un estilo puede retocar: ninguna decide qué fotos entran."""


def style_name(acfg: Mapping[str, Any], name: str | None) -> str:
    """El estilo pedido, o el de por defecto si no hay ninguno o ya no existe en la config."""
    return name if name in acfg["styles"] else acfg["default_style"]


def styled(acfg: Mapping[str, Any], name: str | None = None) -> dict[str, Any]:
    """La config del álbum con el estilo aplicado."""
    st = acfg["styles"][style_name(acfg, name)]
    return merge(acfg, {k: st[k] for k in ALLOWED if k in st})


def labels(acfg: Mapping[str, Any]) -> list[dict[str, str]]:
    return [{"id": k, "label": s["label"], "hint": s.get("hint", "")} for k, s in acfg["styles"].items()]
