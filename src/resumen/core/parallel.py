"""Procesos en paralelo, igual en todos los sistemas."""

from __future__ import annotations

import multiprocessing
import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor


def workers(wanted: int) -> int:
    """Como mucho, los núcleos que hay."""
    return max(1, min(int(wanted), os.cpu_count() or 1))


def process_pool(wanted: int, initializer: Callable | None = None, initargs: tuple = ()) -> ProcessPoolExecutor:
    """Pool con *spawn*: con *fork* (lo normal en Linux), lanzar procesos desde un hilo de la API con
    torch y OpenCV cargados puede dejarlos bloqueados."""
    return ProcessPoolExecutor(
        workers(wanted), mp_context=multiprocessing.get_context("spawn"), initializer=initializer, initargs=initargs
    )
