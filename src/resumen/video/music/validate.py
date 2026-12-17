"""Validación de audios (formato, contenido real y duración)."""

from __future__ import annotations

import json
from pathlib import Path

from resumen.core.errors import UserError
from resumen.core.tools import run_tool, tool

# Extensión admitida → códecs esperados dentro
ALLOWED = {
    ".mp3": {"mp3"},
    ".m4a": {"aac", "alac"},
    ".aac": {"aac"},
    ".wav": {"pcm_s16le", "pcm_s24le", "pcm_s32le", "pcm_f32le", "pcm_u8", "pcm_s16be"},
}
ALL_CODECS = set().union(*ALLOWED.values())


class AudioError(UserError):
    """La canción no vale o no se encuentra."""


def probe_audio(path: Path) -> dict:
    cmd = [
        tool("ffprobe"),
        "-v",
        "error",
        "-show_entries",
        "format=format_name,duration:format_tags=title,artist:stream=codec_type,codec_name,sample_rate,channels",
        "-of",
        "json",
        str(path),
    ]
    data = json.loads(run_tool(cmd).stdout or "{}")
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    return {
        "codec": audio.get("codec_name") if audio else None,
        "sample_rate": int(audio.get("sample_rate") or 0) if audio else 0,
        "channels": int(audio.get("channels") or 0) if audio else 0,
        "duration": float(fmt.get("duration") or 0),
        "format": fmt.get("format_name"),
        "title": tags.get("title"),
        "artist": tags.get("artist"),
    }


def validate_audio(path: Path, original_name: str, cfg: dict) -> dict:
    """Comprueba que el fichero es una canción utilizable. Lanza AudioError si no.

    Devuelve la info de ffprobe más `needs_trim` (si supera max_duration_s).
    """
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED:
        raise AudioError(f"Formato no admitido ({ext or 'sin extensión'}). Sube un MP3, M4A/AAC o WAV.")
    size_mb = path.stat().st_size / 1e6
    if size_mb > cfg["max_upload_mb"]:
        raise AudioError(f"El fichero pesa {size_mb:.0f} MB; el máximo son {cfg['max_upload_mb']} MB.")
    info = probe_audio(path)
    if not info["codec"]:
        raise AudioError("El fichero no contiene audio legible.")
    if info["codec"] not in ALL_CODECS:
        raise AudioError(f"El audio está en {info['codec']}, que no se admite. Sube un MP3, M4A/AAC o WAV.")
    d = info["duration"]
    if d < cfg["min_duration_s"]:
        raise AudioError(f"La canción dura {d:.0f} s; el mínimo son {cfg['min_duration_s']} s.")
    if d > cfg["reject_above_s"]:
        raise AudioError(f"El audio dura {d / 60:.0f} min; el máximo son {cfg['reject_above_s'] // 60} min.")
    info["needs_trim"] = d > cfg["max_duration_s"]
    return info
