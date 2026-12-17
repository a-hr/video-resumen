"""Los viajes añadidos desde la web: cómo los llama el usuario y dónde están sus fotos.

Se guardan en `.cache/trips.json`. La clave de un viaje da nombre a su caché, a sus resultados y a sus
URL, y no cambia aunque cambie el nombre. Una carpeta de samples/ que nadie ha añadido no está aquí:
su clave y su nombre son los de la carpeta.
"""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass
from pathlib import Path

from . import paths
from .jsonio import read_json, write_json
from .text import nfc

trips_lock = threading.RLock()  # para decidir y guardar sin que otra petición se cuele en medio


@dataclass(frozen=True)
class Trip:
    key: str
    name: str
    folder: Path


def _file() -> Path:
    return paths.CACHE / "trips.json"


def _full(folder: Path | str) -> Path:
    return Path(os.path.abspath(paths.absolute(folder)))  # noqa: PTH100 (resolve() seguiría los enlaces)


def same_folder(a: Path | str, b: Path | str) -> bool:
    """También si se llega a ella por un enlace. Con el disco sin conectar, solo cuenta la ruta."""
    a, b = _full(a), _full(b)
    if nfc(os.path.normcase(a)) == nfc(os.path.normcase(b)):
        return True
    try:
        return a.samefile(b)
    except OSError:
        return False


def added_trips() -> list[Trip]:
    if not _file().exists():
        return []
    return [Trip(key, t["name"], _full(t["folder"])) for key, t in read_json(_file()).items()]


def find_trip(folder: Path | str) -> Trip | None:
    """El viaje de esa carpeta de fotos, si el usuario lo ha añadido."""
    return next((t for t in added_trips() if same_folder(t.folder, folder)), None)


def save_trip(trip: Trip) -> None:
    """Añade el viaje o, si su clave ya estaba, lo cambia."""
    full = _full(trip.folder)
    # Las de dentro del proyecto, relativas: así siguen valiendo si el proyecto cambia de sitio
    folder = full.relative_to(paths.ROOT) if full.is_relative_to(paths.ROOT) else full
    with trips_lock:
        doc = read_json(_file()) if _file().exists() else {}
        write_json(_file(), {**doc, trip.key: {"name": trip.name, "folder": folder.as_posix()}})


def is_taken(key: str, folder: Path | str) -> bool:
    """¿Es esa la clave de un viaje añadido que tiene sus fotos en otra carpeta?"""
    taken = {nfc(t.key).casefold() for t in added_trips()}
    return nfc(key).casefold() in taken and find_trip(folder) is None


def key_of(folder: Path | str) -> str:
    trip = find_trip(folder)
    return trip.key if trip else _full(folder).name


def given_name(folder: Path | str) -> str | None:
    """El nombre que el usuario le ha puesto al viaje (None si no le ha puesto ninguno)."""
    trip = find_trip(folder)
    return trip.name if trip else None


def name_of(folder: Path | str) -> str:
    """Cómo llamar al viaje en la interfaz."""
    return given_name(folder) or _full(folder).name
