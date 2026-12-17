"""Programas externos: ffmpeg, ffprobe y exiftool."""

from __future__ import annotations

import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from .config import load_config
from .errors import UserError

# El ffmpeg normal de Homebrew no trae drawtext ni zscale; ffmpeg-full sí, pero no entra en el PATH
FFMPEG_FULL = tuple(
    Path(brew) / "opt" / "ffmpeg-full" / "bin" for brew in ("/opt/homebrew", "/usr/local", "/home/linuxbrew/.linuxbrew")
)


def tool(name: str) -> str:
    """Ruta al programa: la de `tools.<nombre>` en la configuración o, con «auto», la que se encuentre."""
    configured = load_config()["tools"].get(name) or "auto"
    if configured != "auto":
        if found := shutil.which(configured):
            return found
        raise UserError(f"No encuentro «{configured}» (tools.{name} en config.local.yaml).")
    bundled = [str(d / name) for d in FFMPEG_FULL] if name.startswith("ff") else []
    for cand in (*bundled, name):
        if found := shutil.which(cand):
            return found
    raise UserError(
        f"Falta «{name}». Cómo instalarlo: README.md, «Instalación»; compruébalo con `uv run resumen doctor`."
    )


def run_tool(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    """Ejecuta y captura la salida en UTF-8, sea cual sea la codificación del sistema."""
    return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", **kwargs)


FFMPEG_MIN = 7  # `-/filter_complex` y `text_align` de drawtext
FFMPEG_NEEDS = {"-filters": ("drawtext", "zscale", "zoompan", "xfade"), "-encoders": ("libx264", "aac")}


def ffmpeg_problems(path: str) -> list[str]:
    """Lo que le falta a ese ffmpeg para hacer los vídeos (vacío si sirve)."""
    out = []
    found = re.search(r"version n?(\d+)\.", run_tool([path, "-version"]).stdout)  # las de desarrollo no llevan número
    if found and int(found[1]) < FFMPEG_MIN:
        out.append(f"es la versión {found[1]} y hace falta la {FFMPEG_MIN} o posterior")
    for option, names in FFMPEG_NEEDS.items():
        have = set(run_tool([path, "-hide_banner", option]).stdout.split())
        if missing := [n for n in names if n not in have]:
            out.append(f"no trae {', '.join(missing)}")
    return out


@lru_cache
def _usable(path: str) -> None:
    if problems := ffmpeg_problems(path):
        raise UserError(
            f"Este FFmpeg no sirve para hacer el vídeo: {'; '.join(problems)} ({path}). "
            "Cuál instalar: README.md, «Instalación»."
        )


def require_ffmpeg() -> str:
    """Ruta al ffmpeg, tras comprobar (una vez) que puede con el render."""
    path = tool("ffmpeg")
    _usable(path)
    return path
