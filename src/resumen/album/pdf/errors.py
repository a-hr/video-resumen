"""Errores de exportación."""

from __future__ import annotations

from resumen.core.errors import UserError


class RenderError(UserError):
    """No se puede hacer el PDF."""
