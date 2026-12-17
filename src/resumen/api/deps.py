"""Lo que comparten las rutas: carpetas y canciones validadas, y trabajos."""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends, HTTPException, Query

from resumen.core.errors import UserError
from resumen.core.paths import cache_dir
from resumen.core.trips import key_of
from resumen.photos.folders import ANALYSIS, find_folder, in_cache

from .jobs import FolderBusy, JobManager, JobReporter

SONG_RE = re.compile(r"local:[^/\\]+|upload:[0-9a-f]{16}")

jobs = JobManager()


def trip_folder(name: str) -> Path:
    """La carpeta de fotos del viaje que pide la URL (por su clave), tal como está en el disco."""
    folder = find_folder(name)
    if folder is None:
        raise HTTPException(404, f"No existe la carpeta «{name}»")
    cache_dir(folder)  # rechaza los nombres que la app se reserva
    return folder


def analyzed_folder(folder: Annotated[Path, Depends(trip_folder)]) -> Path:
    if not in_cache(folder, *ANALYSIS):
        raise HTTPException(404, "La carpeta aún no está analizada")
    return folder


Folder = Annotated[Path, Depends(trip_folder)]
AnalyzedFolder = Annotated[Path, Depends(analyzed_folder)]


def check_song(song: str) -> str:
    if not SONG_RE.fullmatch(song):
        raise UserError("Esa canción no es válida")
    return song


def song_param(song: Annotated[str, Query(alias="id")]) -> str:
    return check_song(song)


SongId = Annotated[str, Depends(song_param)]


def start_job(kind: str, folder: Path, phases: list[tuple[str, float]], work: Callable[[JobReporter], dict]) -> dict:
    """Lanza un trabajo de la carpeta (uno a la vez) y devuelve su primera instantánea."""
    try:
        return jobs.start(kind, key_of(folder), phases, work).snapshot()
    except FolderBusy as e:
        raise HTTPException(409, str(e)) from e
