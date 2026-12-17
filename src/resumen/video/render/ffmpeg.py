"""Ejecutar FFmpeg con progreso y leer el resultado."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from resumen.core.progress import Reporter
from resumen.core.tools import run_tool, tool

COLOR_TAGS = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def run_ffmpeg(cmd: list[str], rep: Reporter, label: str, total_frames: int, cwd: Path | None = None) -> None:
    """Ejecuta FFmpeg informando del avance (fotogramas hechos / total) al Reporter."""
    # Los errores van a un fichero: si nadie vacía esa tubería mientras se lee el avance, se llena y FFmpeg se para
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen(
            [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]],
            stdout=subprocess.PIPE,
            stderr=errors,
            encoding="utf-8",
            errors="replace",
            cwd=cwd,
        )
        try:
            for line in proc.stdout:
                key, _, value = line.strip().partition("=")
                if key == "frame" and value.isdigit():
                    done = int(value)
                    rep.on_event(label, min(1.0, done / max(total_frames, 1)), f"{done}/{total_frames}")
            code = proc.wait()
        finally:
            proc.kill()  # si el avance ha fallado; con el proceso terminado no hace nada
            proc.stdout.close()
            proc.wait()
        if code != 0:
            errors.seek(0)
            raise RuntimeError(f"FFmpeg falló ({label}):\n{errors.read().decode('utf-8', 'replace')[-2000:]}")


def probe_output(path: Path) -> dict:
    fields = (
        "stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,nb_frames,color_space,color_range,"
        "color_primaries,color_transfer,sample_rate,channels:format=duration,size"
    )
    return json.loads(
        run_tool([tool("ffprobe"), "-v", "error", "-show_entries", fields, "-of", "json", str(path)]).stdout
    )
