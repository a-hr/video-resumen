"""Lectura y escritura de los JSON intermedios."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .files import atomic_path


def read_json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p: Path, data: Any) -> None:
    """Escribe de una vez: quien lea a la vez ve el documento anterior o el nuevo, nunca uno a medias."""
    with atomic_path(p) as tmp:
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
