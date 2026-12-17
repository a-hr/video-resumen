"""Comprobar que el equipo tiene todo lo que necesita la app, y cómo instalar lo que falte."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.tools import ffmpeg_problems, run_tool, tool
from resumen.core.trips import name_of
from resumen.photos.folders import count_photos, photo_folders

from . import node, web

Level = Literal["ok", "info", "warning", "error"]

INSTALL = {
    "ffmpeg": {
        "darwin": "brew install ffmpeg-full",
        "win32": "winget install Gyan.FFmpeg",
        "linux": "brew install ffmpeg-full (o el paquete de tu distribución, si es la versión 7 o posterior)",
    },
    "exiftool": {
        "darwin": "brew install exiftool",
        "win32": "winget install OliverBetz.ExifTool",
        "linux": "sudo apt install libimage-exiftool-perl",
    },
    "node": {
        "darwin": "brew install node",
        "win32": "winget install OpenJS.NodeJS.LTS",
        "linux": "https://nodejs.org/es/download",
    },
}
INSTALL["ffprobe"] = INSTALL["ffmpeg"]  # vienen juntos


@dataclass
class Check:
    name: str
    level: Level  # error: la app no puede funcionar; warning: conviene mirarlo
    detail: str
    fix: str = ""


def install_hint(program: str, platform: str = sys.platform) -> str:
    orders = INSTALL.get(program, {})
    return orders.get(platform, orders.get("linux", ""))


def run_checks() -> Iterator[Check]:
    """Una a una, en el orden en que se enseñan. Un fallo en una no impide ver las demás."""
    for name, check in CHECKS.items():
        try:
            yield check()
        except Exception as e:  # también lo que no se ha podido ni cargar (p. ej. torch sin sus DLL)
            missing = load_config()["tools"].get(name) == "auto"  # si no, es su ruta en config.local.yaml
            yield Check(name, "error", "no está instalado" if missing else str(e), install_hint(name))


def check_python() -> Check:
    return Check("Python", "ok", f"{sys.version.split()[0]} ({sys.platform})")


def check_ffmpeg() -> Check:
    path = tool("ffmpeg")
    if problems := ffmpeg_problems(path):
        return Check("ffmpeg", "error", f"{path}: {'; '.join(problems)}", install_hint("ffmpeg"))
    return Check("ffmpeg", "ok", f"{_first_line(path, '-version').removeprefix('ffmpeg version ').split()[0]} · {path}")


def check_ffprobe() -> Check:
    return Check("ffprobe", "ok", tool("ffprobe"))


def check_exiftool() -> Check:
    path = tool("exiftool")
    return Check("exiftool", "ok", f"{_first_line(path, '-ver')} · {path}")


def check_node() -> Check:
    """Sin Node vale la web ya compilada; sin ella, no hay app."""
    if why := node.problem():
        return Check("node", "error" if web.is_stale() else "warning", f"Node {why}", install_hint("node"))
    return Check("node", "ok", f"{_first_line(shutil.which('node'), '--version')} · {shutil.which('node')}")


def check_gpu() -> Check:
    from resumen.photos.analyze.clip import pick_device

    device = pick_device(load_config()["analysis"]["device"])
    names = {"cuda": "gráfica NVIDIA", "mps": "gráfica de Apple", "cpu": "sin gráfica: el primer análisis tardará más"}
    return Check("gráfica", "ok", f"{names.get(device, device)} ({device})")


def check_models() -> Check:
    size = _size(paths.MODELS)
    if not any((paths.MODELS / "clip").glob("**/snapshots/*/*")):
        return Check("modelos", "info", "se descargan solos la primera vez que analices una carpeta (≈ 600 MB)")
    if not any(paths.MODELS.glob("laion_*")):
        return Check(
            "modelos",
            "warning",
            f"falta el modelo estético ({_gb(size)} descargados)",
            "vuelve a analizar con internet",
        )
    return Check("modelos", "ok", f"descargados ({_gb(size)})")


def check_disk() -> Check:
    free, least = shutil.disk_usage(paths.ROOT).free, load_config()["doctor"]["min_free_gb"]
    detail = f"{_gb(free)} libres; la app ocupa {_gb(_size(paths.CACHE) + _size(paths.OUTPUT))} en .cache y output"
    if free < least * 1e9:
        return Check("disco", "warning", detail, f"deja al menos {least} GB libres")
    return Check("disco", "ok", detail)


def check_folders() -> Check:
    counts = [(name_of(p), count_photos(p)) for p in photo_folders()]
    found = [f"{name} ({n})" for name, n in counts if n]
    if not found:
        return Check("fotos", "info", "aún no hay ninguna carpeta con fotos", "añade un viaje desde la web")
    return Check("fotos", "ok", ", ".join(found))


CHECKS: dict[str, Callable[[], Check]] = {
    "Python": check_python,
    "ffmpeg": check_ffmpeg,
    "ffprobe": check_ffprobe,
    "exiftool": check_exiftool,
    "node": check_node,
    "gráfica": check_gpu,
    "modelos": check_models,
    "disco": check_disk,
    "fotos": check_folders,
}


def _first_line(*cmd: str) -> str:
    out = run_tool(list(cmd)).stdout.strip().splitlines()
    return out[0] if out else "versión desconocida"


def _size(folder: Path) -> int:
    """Lo que ocupa en disco (los modelos traen enlaces: no se cuentan dos veces)."""
    if not folder.is_dir():
        return 0
    files = (Path(base) / name for base, _, names in os.walk(folder) for name in names)
    return sum(f.lstat().st_size for f in files)


def _gb(n: int) -> str:
    return f"{n / 1e9:.1f} GB".replace(".", ",")
