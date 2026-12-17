"""Las carpetas de fotos: las de samples/ y las que se añaden desde la web."""

from __future__ import annotations

import os
from pathlib import Path

from resumen.core import paths
from resumen.core.text import fold_name, nfc
from resumen.core.trips import added_trips, is_taken, key_of, name_of, same_folder

from .ingest.scan import IMAGE_EXT, list_files

ANALYSIS = ("assets.json", "analysis.json", "embeddings.npz")  # lo que deja una carpeta analizada


def sample_folders() -> list[Path]:
    """Cada subcarpeta de samples/ (ninguna si samples/ no existe)."""
    if not paths.SAMPLES.is_dir():
        return []
    return sorted(p for p in paths.SAMPLES.iterdir() if p.is_dir() and not p.is_symlink() and p.name[0] != ".")


def photo_folders() -> list[Path]:
    """Las carpetas de todos los viajes, por orden alfabético de sus nombres.

    Faltan las añadidas que ahora no están (p. ej. en un disco sin conectar) y las de samples/ que
    se llaman igual que un viaje añadido: compartirían su caché.
    """
    samples = [p for p in sample_folders() if not is_taken(p.name, p)]
    here = [t.folder for t in added_trips() if os.path.isdir(t.folder)]  # noqa: PTH112 (is_dir() falla sin red)
    added = [p for p in here if not any(same_folder(p, s) for s in samples)]
    return sorted([*samples, *added], key=lambda p: fold_name(name_of(p)))


def find_folder(name: str) -> Path | None:
    """La carpeta del viaje con esa clave, aunque una lleve las tildes compuestas y la otra no.

    Solo puede devolver las de la lista: no hay clave que lleve a otro sitio del disco.
    """
    return next((p for p in photo_folders() if nfc(key_of(p)) == nfc(name)), None)


def count_photos(folder: Path) -> int:
    return sum(f.suffix.lower() in IMAGE_EXT for f in list_files(folder))


def in_cache(folder: Path | str, *files: str) -> bool:
    """¿Tiene ya la carpeta todos esos ficheros en su caché? No crea nada por preguntar."""
    return all((paths.CACHE / key_of(folder) / f).exists() for f in files)
