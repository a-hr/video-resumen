"""Análisis de la canción con librosa, cacheado por hash del contenido (no por nombre).

Resultado: tempo, beats, downbeats aproximados (cada 4 beats), curva de energía,
forma de onda para la vista de depuración y dónde termina la intro.
"""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

import numpy as np

from resumen.core import paths
from resumen.core.jsonio import read_json, write_json
from resumen.core.paths import absolute
from resumen.core.tools import tool

from .sources import AudioTrack, UserUploadSource
from .validate import AudioError

ANALYSIS_VERSION = "a1"
HOP = 512
ENERGY_HZ = 10
WAVE_HZ = 20

_analyzing = threading.Lock()  # la web pide a la vez la ficha y el montaje: que no se analice dos veces


def decode(path: str, sr: int) -> np.ndarray:
    """Audio mono float32 vía ffmpeg (lee MP3, AAC/M4A y WAV por igual)."""
    cmd = [tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(absolute(path))]
    res = subprocess.run([*cmd, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True)
    if res.returncode != 0 or not res.stdout:
        raise AudioError(
            f"No se puede leer la canción {Path(path).name}: {res.stderr.decode('utf-8', 'replace')[-300:]}"
        )
    return np.frombuffer(res.stdout, np.float32)


def _norm(x: np.ndarray) -> np.ndarray:
    lo, hi = np.percentile(x, 5), np.percentile(x, 95)
    return np.clip((x - lo) / (hi - lo + 1e-9), 0, 1)


def _smooth(x: np.ndarray, n: int) -> np.ndarray:
    if n <= 1:
        return x
    k = np.hanning(n)
    return np.convolve(x, k / k.sum(), mode="same")


def regularize_beats(beats: np.ndarray, duration: float) -> tuple[np.ndarray, int, int]:
    """Rellena huecos dentro de la rejilla y la extiende hasta el principio y el final de
    la canción con el periodo mediano. Devuelve (beats, primer detectado, último detectado)."""
    period = float(np.median(np.diff(beats)))
    filled = [beats[0]]
    for b in beats[1:]:
        gap = b - filled[-1]
        n = int(round(gap / period))
        for _ in range(1, n):  # hueco de varios beats: interpolar
            filled.append(filled[-1] + gap / n)
        filled.append(b)
    head = []
    t = filled[0] - period
    while t >= 0:
        head.insert(0, t)
        t -= period
    tail = []
    t = filled[-1] + period
    while t <= duration - 0.05:
        tail.append(t)
        t += period
    out = np.array(head + filled + tail)
    return out, len(head), len(head) + len(filled) - 1


def analyze_audio(y: np.ndarray, sr: int, cfg: dict) -> dict:
    import librosa

    duration = len(y) / sr
    oenv = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    tempo, frames = librosa.beat.beat_track(onset_envelope=oenv, sr=sr, hop_length=HOP, units="frames")
    tempo = float(np.atleast_1d(tempo)[0])
    detected = librosa.frames_to_time(frames, sr=sr, hop_length=HOP)
    if len(detected) < 8:
        raise AudioError("No se detecta un ritmo claro en la canción: prueba con otra que tenga percusión.")
    beats, first_det, last_det = regularize_beats(detected, duration)

    # Compás aproximado: la fase (0–3) cuyos beats concentran más ataque y graves
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    low = librosa.feature.rms(y=librosa.effects.preemphasis(y, coef=-0.97), hop_length=HOP)[0]
    bf = np.clip(librosa.time_to_frames(beats, sr=sr, hop_length=HOP), 0, len(oenv) - 1)
    accent = _norm(oenv)[bf] + _norm(low)[bf]
    phase = int(np.argmax([accent[p::4].mean() for p in range(4)]))

    # Energía: RMS + fuerza de ataques, suavizada ~1,5 s, normalizada a 0–1 en la canción
    fps = sr / HOP
    energy = _smooth(0.6 * _norm(rms) + 0.4 * _norm(oenv[: len(rms)]), int(1.5 * fps))
    energy = _norm(energy)
    t_frames = np.arange(len(energy)) / fps
    t10 = np.arange(0, duration, 1 / ENERGY_HZ)
    energy10 = np.interp(t10, t_frames, energy)

    # Fin de la intro: primer punto con energía sostenida por encima del umbral
    sustain = int(cfg["intro_sustain_s"] * ENERGY_HZ)
    above = energy10 >= cfg["intro_energy"]
    intro_end = 0.0
    for i in range(len(above) - sustain):
        if above[i : i + sustain].all():
            intro_end = float(t10[i])
            break

    # Forma de onda (mín/máx por intervalo) para la vista de depuración
    step = sr // WAVE_HZ
    n = len(y) // step
    blocks = y[: n * step].reshape(n, step)
    wave = np.stack([blocks.min(1), blocks.max(1)], 1)

    return {
        "version": ANALYSIS_VERSION,
        "duration": round(duration, 3),
        "tempo": round(tempo, 2),
        "beat_period": round(float(np.median(np.diff(beats))), 4),
        "beats": [round(float(b), 4) for b in beats],
        "detected_range": [first_det, last_det],
        "downbeat_phase": phase,
        "intro_end": round(intro_end, 2),
        "energy_hz": ENERGY_HZ,
        "energy": [round(float(e), 3) for e in energy10],
        "wave_hz": WAVE_HZ,
        "wave": [[round(float(a), 3), round(float(b), 3)] for a, b in wave],
    }


def analysis_path(content_hash: str) -> Path:
    return paths.CACHE / "music" / f"{content_hash[:20]}_{ANALYSIS_VERSION}.json"


def load_analysis(content_hash: str) -> dict:
    """El análisis ya hecho de una canción (por ejemplo, la de una timeline guardada)."""
    path = analysis_path(content_hash)
    if not path.exists():
        raise AudioError("Falta el análisis de la canción: vuelve a generar el montaje.")
    return read_json(path)


def analyze_track(track: AudioTrack, cfg: dict) -> dict:
    """Análisis de la canción, cacheado por hash del contenido."""
    with _analyzing:
        if analysis_path(track.content_hash).exists():
            return load_analysis(track.content_hash)
        doc = analyze_audio(decode(track.path, cfg["sample_rate"]), cfg["sample_rate"], cfg)
        doc["content_hash"] = track.content_hash
        doc["title"] = track.title
        write_json(analysis_path(track.content_hash), doc)
        return doc


def add_song(
    src: Path, original_name: str | None = None, source: UserUploadSource | None = None
) -> tuple[AudioTrack, dict]:
    """(canción, análisis) de un fichero del usuario, que queda guardado. Si no sirve para montar
    un vídeo, no se queda en la lista."""
    source = source or UserUploadSource()
    track = source.add(src, original_name)
    try:
        return track, analyze_track(track, source.cfg)
    except AudioError:
        source.remove(track.track_id)
        raise
