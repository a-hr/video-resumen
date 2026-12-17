"""Escribir ficheros sin que nadie vea uno a medias."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


def replace_file(tmp: Path, dest: Path, tries: int = 10) -> None:
    """Pone `tmp` en el sitio de `dest`. En Windows no se puede mientras alguien lo tenga abierto:
    una lectura dura un instante, así que se insiste un poco antes de rendirse."""
    for left in range(tries - 1, -1, -1):
        try:
            tmp.replace(dest)
            return
        except PermissionError:
            if not left:
                raise
            time.sleep(0.05)


@contextmanager
def atomic_path(dest: Path) -> Iterator[Path]:
    """Ruta temporal donde escribir; al salir ocupa el sitio de `dest` (o se borra, si algo falla).

    Es única por proceso e hilo, y conserva la extensión: hay quien elige el formato por ella.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.stem}.{os.getpid()}-{threading.get_ident()}.tmp{dest.suffix}")
    try:
        yield tmp
        replace_file(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
