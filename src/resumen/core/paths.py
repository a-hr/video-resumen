"""Rutas del proyecto y claves de caché.

Las rutas se usan como `paths.CACHE`, sin importarlas sueltas: así los tests (o una
configuración propia) las cambian en un solo sitio.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .errors import UserError

ROOT = Path(__file__).resolve().parents[3]

# Datos del usuario: solo lectura
SAMPLES = ROOT / "samples"
MUSIC = ROOT / "music"

# Lo que genera la app
CACHE = ROOT / ".cache"
DERIVED = CACHE / "derived"
MODELS = CACHE / "models"
GEO = CACHE / "geo"
OUTPUT = ROOT / "output"

# Lo que trae el repositorio
FONTS = ROOT / "assets" / "fonts"
WEB = ROOT / "frontend" / "dist"


def rel(p: Path | str) -> str:
    """Ruta relativa a la raíz del proyecto (lo que se guarda en los JSON), siempre con «/»."""
    p = Path(p).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def absolute(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else ROOT / p


def typed(folder: Path | str) -> str:
    """Una carpeta, tal como se teclea en una orden de la terminal."""
    full = Path(os.path.abspath(absolute(folder)))  # noqa: PTH100 (sin seguir enlaces: samples/ puede ser uno)
    return f'"{(full.relative_to(ROOT) if full.is_relative_to(ROOT) else full).as_posix()}"'


def file_key(p: Path) -> str:
    """Clave de caché: ruta + mtime + tamaño."""
    st = p.stat()
    raw = f"{rel(p)}|{st.st_mtime_ns}|{st.st_size}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


# Carpetas de .cache/ que no son de ningún viaje
RESERVED = {"derived", "fonts", "geo", "models", "music", "render_assets", "uploads"}


def cache_dir(folder: Path | str) -> Path:
    """Dónde está (o estaría) la caché de una carpeta de fotos, sin crearla."""
    from . import trips  # aquí: ese módulo usa estas rutas

    key = trips.key_of(folder)
    if key.lower() in RESERVED:
        raise UserError(f"La carpeta no se puede llamar «{key}» (la app usa ese nombre): cámbiaselo.")
    if trips.is_taken(key, folder):
        raise UserError(f"Ya has añadido otro viaje que se guarda como «{key}»: cambia el nombre de la carpeta.")
    return CACHE / key


def folder_cache(folder: Path | str) -> Path:
    """La caché de una carpeta de fotos, creándola si hace falta."""
    d = cache_dir(folder)
    d.mkdir(parents=True, exist_ok=True)
    return d
