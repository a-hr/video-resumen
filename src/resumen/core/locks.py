"""Cerrojos por carpeta de fotos."""

from __future__ import annotations

import threading
from pathlib import Path

from .paths import cache_dir

_locks: dict[tuple[Path, str], threading.RLock] = {}
_guard = threading.Lock()


def folder_lock(folder: Path | str, use: str = "json") -> threading.RLock:
    """Para leer y escribir seguidos los JSON de una carpeta sin que otra petición se cuele en medio.

    Es reentrante (la timeline llama a la selección) y solo dentro del proceso. Se coge para
    operaciones cortas, nunca durante un análisis entero: lo que dure y solo choque consigo
    mismo, como un render, lleva otro `use`.
    """
    with _guard:
        return _locks.setdefault((cache_dir(folder), use), threading.RLock())
