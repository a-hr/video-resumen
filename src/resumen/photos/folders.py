"""Las carpetas de fotos de samples/."""

from __future__ import annotations

from pathlib import Path

from resumen.core import paths
from resumen.core.text import nfc

from .ingest.scan import IMAGE_EXT, list_files

ANALYSIS = ("assets.json", "analysis.json", "embeddings.npz")  # lo que deja una carpeta analizada


def photo_folders() -> list[Path]:
    """Cada subcarpeta de samples/, por orden alfabético (ninguna si samples/ no existe)."""
    if not paths.SAMPLES.is_dir():
        return []
    return sorted(p for p in paths.SAMPLES.iterdir() if p.is_dir() and not p.is_symlink() and p.name[0] != ".")


def find_folder(name: str) -> Path | None:
    """La carpeta de samples/ con ese nombre, aunque uno lleve las tildes compuestas y el otro no.

    Solo puede devolver subcarpetas directas: no hay nombre que saque de samples/.
    """
    return next((p for p in photo_folders() if nfc(p.name) == nfc(name)), None)


def count_photos(folder: Path) -> int:
    return sum(f.suffix.lower() in IMAGE_EXT for f in list_files(folder))


def in_cache(folder: Path | str, *files: str) -> bool:
    """¿Tiene ya la carpeta todos esos ficheros en su caché? No crea nada por preguntar."""
    return all((paths.CACHE / Path(folder).name / f).exists() for f in files)
