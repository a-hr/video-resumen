"""Canciones: las de music/, las subidas, su análisis y la preescucha."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.paths import absolute
from resumen.video.music.analysis import add_song, analyze_track
from resumen.video.music.sources import AudioTrack, LocalFolderSource, UserUploadSource, resolve_track
from resumen.video.music.validate import AudioError

from ..deps import SongId
from ..payloads import track_payload

AUDIO_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".aac": "audio/aac", ".wav": "audio/wav"}

router = APIRouter(prefix="/api/music")


@router.get("")
def get_music() -> dict:
    local = load_config()["api"]["dev_local_music"] and paths.MUSIC.is_dir()
    return {
        "local": [track_payload(t) for t in LocalFolderSource().list()] if local else [],
        "uploads": [track_payload(t) for t in UserUploadSource().list()],
    }


@router.post("/upload")
async def upload_music(file: UploadFile = File(...)) -> dict:
    name = file.filename or "audio"
    received = await _receive(file, Path(name).suffix.lower(), load_config()["music"]["max_upload_mb"])
    try:
        track, analysis = await asyncio.to_thread(add_song, received, name)
    finally:
        received.unlink(missing_ok=True)
    return {**track_payload(track), "tempo": analysis["tempo"], "intro_end": analysis["intro_end"]}


async def _receive(file: UploadFile, suffix: str, max_mb: int) -> Path:
    """Guarda lo subido en un temporal, sin pasar nunca del tamaño máximo."""
    tmp_dir = paths.CACHE / "uploads" / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    size = 0
    with tempfile.NamedTemporaryFile(dir=tmp_dir, suffix=suffix, delete=False) as tmp:
        while (chunk := await file.read(1 << 20)) and size <= max_mb * 1_000_000:
            size += len(chunk)
            tmp.write(chunk)
    if size > max_mb * 1_000_000:
        Path(tmp.name).unlink()
        raise UserError(f"El fichero supera el máximo de {max_mb} MB.")
    return Path(tmp.name)


@router.get("/info")
def music_info(song: SongId) -> dict:
    t = _track(song)
    a = analyze_track(t, load_config()["music"])
    return {**track_payload(t), "tempo": a["tempo"], "intro_end": a["intro_end"]}


@router.get("/audio")
def music_audio(song: SongId) -> FileResponse:
    """Preescucha de la canción (solo en este equipo: las subidas no tienen URL pública)."""
    path = absolute(_track(song).path)
    return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix.lower(), "application/octet-stream"))


def _track(song: str) -> AudioTrack:
    try:
        return resolve_track(song)
    except AudioError as e:
        raise HTTPException(404, str(e)) from e
