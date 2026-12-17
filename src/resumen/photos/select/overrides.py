"""Fotos fijadas o excluidas a mano en el vídeo (overrides.json)."""

from __future__ import annotations

from pathlib import Path

from resumen.core.jsonio import read_json, write_json
from resumen.core.paths import cache_dir


def load_overrides(folder: Path | str) -> dict[str, str]:
    """{id: "pinned" | "excluded"}"""
    p = cache_dir(folder) / "overrides.json"
    return read_json(p) if p.exists() else {}


def save_overrides(folder: Path | str, overrides: dict[str, str]) -> None:
    write_json(cache_dir(folder) / "overrides.json", dict(sorted(overrides.items())))
