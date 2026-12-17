"""Añadir un viaje: qué carpetas valen, cómo se llama y con qué clave se guarda."""

from __future__ import annotations

import re
from pathlib import Path

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json
from resumen.core.text import fold_name, nfc
from resumen.core.trips import Trip, added_trips, find_trip, is_taken, name_of, same_folder, save_trip, trips_lock

from .folders import count_photos, photo_folders, sample_folders

MAX_NAME = 60
MAX_KEY = 40  # con los sufijos de vídeos y PDF, cabe en lo que admite cualquier disco
NOT_IN_FILES = re.compile(r'[<>:"/\\|?*]')
WINDOWS_DEVICE = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


def known_folder(chosen: Path) -> Path:
    """La carpeta elegida, como la conoce la app: las de samples/ valen también a través de un enlace."""
    return next((p for p in sample_folders() if p.samefile(chosen)), chosen.resolve())


def check_folder(folder: Path) -> int:
    """Cuántas fotos tiene una carpeta que se puede añadir; si no se puede, explica por qué."""
    full, label = folder.resolve(), folder.name or str(folder)  # la raíz de un disco de Windows no tiene nombre
    own = [p.resolve() for p in (paths.ROOT, paths.CACHE, paths.OUTPUT, paths.MUSIC, paths.SAMPLES)]
    if any(p.is_relative_to(full) for p in (Path.home().resolve(), *own)):
        raise UserError(f"En «{label}» hay mucho más que un viaje: elige solo la de sus fotos.")
    if any(full.is_relative_to(p) for p in own) and not full.is_relative_to(paths.SAMPLES.resolve()):
        raise UserError("Esa carpeta es de la propia app: elige la que tiene las fotos del viaje.")
    try:
        next(folder.iterdir(), None)
    except OSError as e:
        raise UserError(
            f"El sistema no deja leer «{label}». Si es un Mac, da permiso a la terminal en "
            "Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas."
        ) from e
    if not (n := count_photos(folder)):
        raise UserError(f"En «{label}» no hay fotos HEIC, JPG ni PNG. Elige otra carpeta.")
    return n


def add_trip(folder: Path, name: str) -> str:
    """Añade el viaje, o le cambia el nombre si ya estaba. Devuelve su clave."""
    name = " ".join(nfc("".join(c if c.isprintable() else " " for c in name)).split())
    if not name:
        raise UserError("Ponle un nombre al viaje.")
    if len(name) > MAX_NAME:
        raise UserError(f"El nombre es demasiado largo: como mucho, {MAX_NAME} letras.")
    check_folder(folder)
    with trips_lock:
        others = [p for p in photo_folders() if not same_folder(p, folder)]
        if fold_name(name) in {fold_name(name_of(p)) for p in others}:
            raise UserError(f"Ya hay un viaje que se llama «{name}»: ponle otro nombre.")
        known = find_trip(folder)
        key = known.key if known else _key_in_use(folder) or _new_key(name)
        save_trip(Trip(key, name, folder))
    return key


def _key_in_use(folder: Path) -> str | None:
    """El nombre de la carpeta, si es su clave desde antes: así no se pierde lo que ya tenga hecho."""
    key = folder.name
    if not key or key.lower() in paths.RESERVED or is_taken(key, folder):
        return None
    samples = sample_folders()
    if folder in samples:
        return key
    assets = paths.CACHE / key / "assets.json"  # de fuera de samples/, si se usó desde la terminal
    if _fold(key) in {_fold(p.name) for p in samples} or not assets.exists():
        return None
    return key if same_folder(read_json(assets)["folder"], folder) else None


def _fold(key: str) -> str:
    return nfc(key).casefold()


def _new_key(name: str) -> str:
    """Una clave que se parezca al nombre, valga como nombre de fichero en cualquier sistema y no esté cogida."""
    base = " ".join(NOT_IN_FILES.sub(" ", name).split())[:MAX_KEY].strip(" .")
    if not base or WINDOWS_DEVICE.fullmatch(base):
        base = f"Viaje {base}".strip()
    cached = [p.name for p in paths.CACHE.iterdir()] if paths.CACHE.is_dir() else []
    taken = {*paths.RESERVED, *cached, *(p.name for p in sample_folders()), *(t.key for t in added_trips())}
    folded = {_fold(k) for k in taken}
    # Tampoco el de unos resultados que siguen ahí: parecerían de este viaje, y los sobrescribiría
    results = [_fold(p.name) for p in paths.OUTPUT.iterdir()] if paths.OUTPUT.is_dir() else []
    n, key = 1, base
    while _fold(key) in folded or any(r.startswith(f"{_fold(key)}_") for r in results):
        n += 1
        key = f"{base} {n}"
    return key
