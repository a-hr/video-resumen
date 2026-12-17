"""Fuentes de música detrás de un interfaz común (MusicSource).

El resto del pipeline solo recibe un AudioTrack (fichero local + título, duración y
origen) y no sabe de dónde viene. Para añadir una fuente nueva basta con implementar
MusicSource y registrarla en SOURCES; ni la timeline ni el render cambian.
"""

from __future__ import annotations

import hashlib
import re
import shutil
from collections.abc import Callable, Iterable
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.files import atomic_path
from resumen.core.jsonio import read_json, write_json
from resumen.core.paths import rel
from resumen.core.text import nfc
from resumen.core.tools import run_tool, tool

from .validate import ALLOWED, AudioError, probe_audio, validate_audio


@dataclass
class AudioTrack:
    path: str  # fichero local (relativo a la raíz si está dentro del proyecto)
    title: str
    duration: float
    origin: str  # "local" | "upload"
    track_id: str  # id dentro de su fuente («local:…», «upload:…»)
    content_hash: str  # sha256 del contenido: clave de la caché de beats
    artist: str | None = None


UPLOAD_ID = re.compile(r"[0-9a-f]{16}")


class MusicSource(Protocol):
    kind: str

    def list(self) -> list[AudioTrack]: ...

    def get(self, track_id: str) -> AudioTrack: ...


def sha256_file(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _track(path: Path, origin: str, track_id: str, title: str | None = None) -> AudioTrack:
    """`title`: si el usuario la subió con otro nombre; si no, el de las etiquetas o el del fichero."""
    info = probe_audio(path)
    if not info["codec"]:
        raise AudioError(f"{path.name} no contiene audio legible.")
    return AudioTrack(
        path=rel(path),
        title=title or nfc(info["title"] or path.stem),
        artist=info["artist"],
        duration=round(info["duration"], 3),
        origin=origin,
        track_id=track_id,
        content_hash=sha256_file(path),
    )


def _readable(files: Iterable[Path], load: Callable[[Path], AudioTrack]) -> list[AudioTrack]:
    """Las que se pueden usar: una canción dañada no debe dejar sin las demás."""
    out = []
    for f in files:
        with suppress(AudioError):
            out.append(load(f))
    return out


class LocalFolderSource:
    """Canciones de music/ (se ofrecen en la web con `api.dev_local_music`)."""

    kind = "local"

    def __init__(self, folder: Path | None = None):
        self.folder = folder or paths.MUSIC

    def _files(self) -> list[Path]:
        if not self.folder.is_dir():
            return []
        return sorted(p for p in self.folder.iterdir() if p.suffix.lower() in ALLOWED and not p.name.startswith("."))

    def _load(self, p: Path) -> AudioTrack:
        return _track(p, self.kind, f"local:{p.name}")

    def list(self) -> list[AudioTrack]:
        return _readable(self._files(), self._load)

    def get(self, track_id: str) -> AudioTrack:
        name = nfc(track_id.removeprefix("local:"))
        files = self._files()
        exact = [p for p in files if nfc(p.name) == name]
        partial = [p for p in files if name.lower() in nfc(p.name).lower()]
        matches = exact or partial
        if not files:
            raise AudioError("No hay canciones en music/: copia ahí un MP3, M4A/AAC o WAV.")
        if len(matches) != 1:
            found = "Hay varias canciones que encajan con" if matches else "No encuentro la canción"
            opts = ", ".join(nfc(p.name) for p in matches or files)
            raise AudioError(f"{found} «{name}» en music/. Elige una: {opts}")
        return self._load(matches[0])


class UserUploadSource:
    """Canciones subidas por el usuario.

    Se validan (formato, contenido, duración), se recortan si son muy largas y se guardan
    en .cache/uploads/<hash><ext> con un .json de metadatos. Solo se usan para el montaje
    de quien las sube: no se exponen en ninguna URL pública ni se comparten.
    """

    kind = "upload"

    def __init__(self, root: Path | None = None, cfg: dict | None = None):
        self.root = root or paths.CACHE / "uploads"
        self.cfg = cfg or load_config()["music"]

    def add(self, src: Path, original_name: str | None = None) -> AudioTrack:
        if not src.is_file():
            raise AudioError(f"No existe el fichero {src}.")
        original_name = original_name or src.name
        info = validate_audio(src, original_name, self.cfg)
        ext = Path(original_name).suffix.lower()
        uid = sha256_file(src)[:16]  # mismo fichero subido dos veces → mismo id, sin reanalizar
        dest = self.root / f"{uid}{ext}"
        meta_path = self.root / f"{uid}.json"
        if not (dest.exists() and meta_path.exists()):
            with atomic_path(dest) as tmp:
                if info["needs_trim"]:
                    self._trim(src, tmp)
                else:
                    shutil.copyfile(src, tmp)
            meta = {
                "id": uid,
                "original_name": original_name,
                "title": info["title"] or Path(original_name).stem,
                "artist": info["artist"],
                "codec": info["codec"],
                "original_duration": info["duration"],
                "trimmed": info["needs_trim"],
                "uploaded_at": datetime.now().astimezone().isoformat(),
            }
            write_json(meta_path, meta)
        return self.get(f"upload:{uid}")

    def _trim(self, src: Path, out: Path) -> None:
        cmd = [tool("ffmpeg"), "-v", "error", "-y", "-nostdin", "-i", str(src), "-t", str(self.cfg["max_duration_s"])]
        res = run_tool([*cmd, "-map", "0:a:0", "-c", "copy", str(out)])
        if res.returncode != 0:
            raise AudioError(f"No se ha podido recortar la canción: {res.stderr.strip()[-300:]}")

    def _files(self, track_id: str) -> tuple[Path, Path]:
        """(audio, metadatos) de una canción subida."""
        uid = track_id.removeprefix("upload:")
        if not UPLOAD_ID.fullmatch(uid):  # con él se forman rutas
            raise AudioError(f"«{uid}» no es el identificador de una canción subida.")
        audio = next((p for ext in ALLOWED if (p := self.root / f"{uid}{ext}").exists()), None)
        meta_path = self.root / f"{uid}.json"
        if audio is None or not meta_path.exists():
            raise AudioError(f"No existe la canción subida «{uid}».")
        return audio, meta_path

    def get(self, track_id: str) -> AudioTrack:
        audio, meta_path = self._files(track_id)
        return _track(audio, self.kind, f"upload:{meta_path.stem}", title=read_json(meta_path)["title"])

    def remove(self, track_id: str) -> None:
        for f in self._files(track_id):
            f.unlink()

    def list(self) -> list[AudioTrack]:
        return _readable(sorted(self.root.glob("*.json")), lambda p: self.get(f"upload:{p.stem}"))


SOURCES: dict[str, type[MusicSource]] = {"local": LocalFolderSource, "upload": UserUploadSource}


def resolve_track(spec: str) -> AudioTrack:
    """«local:cancion.mp3», «upload:1a2b…» o un nombre suelto (se busca en music/)."""
    kind, sep, _ = spec.partition(":")
    if not sep or kind not in SOURCES:
        return LocalFolderSource().get(spec)
    return SOURCES[kind]().get(spec)
