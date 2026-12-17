"""Errores que se explican al usuario tal cual, sin traza (CLI) ni «500» (web)."""

from __future__ import annotations


class UserError(ValueError):
    """Algo que el usuario puede arreglar: falta un fichero, un programa o un ajuste no vale."""
