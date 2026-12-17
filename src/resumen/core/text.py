"""Comparar y dar formato a textos."""

from __future__ import annotations

import unicodedata


def nfc(s: str) -> str:
    """macOS guarda los nombres de fichero en NFD («n» + tilde); comparamos en NFC."""
    return unicodedata.normalize("NFC", s)


def fold_name(s: str) -> str:
    """Sin acentos ni mayúsculas, para comparar nombres de lugar."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower().strip()


def fmt_decimal(x: float, nd: int = 1) -> str:
    """Número para leer, con coma decimal."""
    return f"{x:.{nd}f}".replace(".", ",")
