"""Canciones: validación, guardado y análisis (con audios sintéticos)."""

import math
import subprocess
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.tools import tool
from resumen.video.music import analysis as song_analysis
from resumen.video.music.analysis import add_song, analysis_path, load_analysis
from resumen.video.music.sources import LocalFolderSource, UserUploadSource, resolve_track
from resumen.video.music.validate import AudioError, validate_audio

pytestmark = pytest.mark.ffmpeg

CFG = {"min_duration_s": 15, "max_duration_s": 30, "reject_above_s": 60, "max_upload_mb": 80}


def tone(path, seconds, codec_args=()):
    source = f"sine=frequency=440:duration={seconds}:sample_rate=22050"
    cmd = [tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", source, *codec_args, str(path)]
    subprocess.run(cmd, check=True)
    return path


def metronome(path, seconds=20, bpm=120, rate=22050):
    """Golpes graves a tempo fijo, con el primero de cada compás más fuerte."""
    t = np.arange(int(0.08 * rate)) / rate
    hit = np.sin(2 * math.pi * 90 * t) * np.exp(-40 * t)
    y = np.zeros(int(seconds * rate))
    for k in range(int(seconds * bpm / 60)):
        i = int(k * 60 / bpm * rate)
        y[i : i + len(hit)] += hit * (0.9 if k % 4 == 0 else 0.5)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((y * 32000).astype("<i2").tobytes())
    return path


def test_accepts_valid_mp3_m4a_and_wav(tmp_path):
    for name, args in (("a.mp3", ()), ("a.m4a", ("-c:a", "aac")), ("a.wav", ())):
        info = validate_audio(tone(tmp_path / name, 20, args), name, CFG)
        assert 19 < info["duration"] < 21 and not info["needs_trim"]


def test_rejects_too_short(tmp_path):
    with pytest.raises(AudioError, match="mínimo"):
        validate_audio(tone(tmp_path / "corta.wav", 8), "corta.wav", CFG)


def test_rejects_way_too_long(tmp_path):
    with pytest.raises(AudioError, match="máximo"):
        validate_audio(tone(tmp_path / "larga.wav", 70), "larga.wav", CFG)


def test_rejects_unsupported_extension(tmp_path):
    p = tone(tmp_path / "a.ogg", 20)
    with pytest.raises(AudioError, match="Formato no admitido"):
        validate_audio(p, "a.ogg", CFG)


def test_rejects_fake_audio_file(tmp_path):
    p = tmp_path / "falsa.mp3"
    p.write_text("esto no es una canción", encoding="utf-8")
    with pytest.raises(AudioError, match="no contiene audio"):
        validate_audio(p, "falsa.mp3", CFG)


def test_rejects_too_big_file(tmp_path):
    with pytest.raises(AudioError, match="pesa"):
        validate_audio(tone(tmp_path / "a.wav", 20), "a.wav", {**CFG, "max_upload_mb": 0.1})


def test_upload_trims_long_songs_and_dedupes(tmp_path):
    src = UserUploadSource(root=tmp_path / "uploads", cfg=CFG)
    song = tone(tmp_path / "Mi canción.wav", 45)
    t = src.add(song)
    assert t.origin == "upload" and t.track_id.startswith("upload:")
    assert 29 < t.duration <= 30.1  # recortada a max_duration_s
    assert t.title == "Mi canción"
    # Subir el mismo fichero otra vez → mismo id y mismo hash (no se reanaliza)
    t2 = src.add(song)
    assert t2.track_id == t.track_id and t2.content_hash == t.content_hash
    assert len(list((tmp_path / "uploads").glob("*.wav"))) == 1


def test_upload_rejection_leaves_nothing_behind(tmp_path):
    src = UserUploadSource(root=tmp_path / "uploads", cfg=CFG)
    with pytest.raises(AudioError):
        src.add(tone(tmp_path / "corta.wav", 5))
    assert not (tmp_path / "uploads").exists() or not any((tmp_path / "uploads").iterdir())


@pytest.mark.parametrize("uid", ["../../config", "", "ABCDEF0123456789", "0123456789abcde*"])
def test_upload_ids_that_are_not_ids_are_rejected(tmp_path, uid):
    with pytest.raises(AudioError, match="no es el identificador"):
        UserUploadSource(root=tmp_path, cfg=CFG).get(f"upload:{uid}")


def test_unknown_upload(tmp_path):
    with pytest.raises(AudioError, match="No existe la canción"):
        UserUploadSource(root=tmp_path, cfg=CFG).get("upload:0123456789abcdef")


def test_music_folder_may_not_exist_or_have_damaged_files(tmp_path):
    assert LocalFolderSource(tmp_path / "music").list() == []
    with pytest.raises(AudioError, match="No hay canciones en music/"):
        LocalFolderSource(tmp_path / "music").get("local:x")
    (tmp_path / "rota.mp3").write_bytes(b"nada")
    tone(tmp_path / "Canción.wav", 16)
    source = LocalFolderSource(tmp_path)
    assert [t.title for t in source.list()] == ["Canción"]
    assert source.get("canci").title == "Canción"


def test_song_without_rhythm_is_not_kept(workspace):
    silence = workspace / "silencio.wav"
    cmd = [tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", "20", str(silence)]
    subprocess.run(cmd, check=True)
    with pytest.raises(AudioError, match="ritmo claro"):
        add_song(silence)
    assert UserUploadSource().list() == [] and list((paths.CACHE / "uploads").iterdir()) == []


def test_song_is_analyzed_once_and_found_by_its_hash(workspace):
    track, analysis = add_song(metronome(workspace / "golpes.wav"), "Golpes.wav")
    assert track.title == "Golpes" and abs(analysis["beat_period"] - 0.5) < 0.02
    assert load_analysis(track.content_hash) == analysis
    assert resolve_track(track.track_id) == track
    analysis_path(track.content_hash).unlink()
    with pytest.raises(AudioError, match="vuelve a generar"):
        load_analysis(track.content_hash)


def test_two_requests_at_once_analyze_the_song_once(workspace, monkeypatch):
    song = workspace / "music" / "pulso.wav"
    metronome(song)
    track = LocalFolderSource().list()[0]
    runs = []
    real = song_analysis.analyze_audio
    monkeypatch.setattr(song_analysis, "analyze_audio", lambda *a: runs.append(1) or real(*a))
    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(lambda _: song_analysis.analyze_track(track, load_config()["music"]), range(2))
    assert len(runs) == 1 and first["beats"] == second["beats"]
