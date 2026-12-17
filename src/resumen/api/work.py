"""Lo que hacen los trabajos y varias rutas a la vez: analizar una carpeta y montar la timeline."""

from __future__ import annotations

from pathlib import Path

from resumen.core import paths
from resumen.core.config import check_option, load_config
from resumen.core.errors import UserError
from resumen.core.progress import Reporter
from resumen.core.trips import key_of

from .deps import check_song
from .jobs import JobReporter
from .schemas import Settings


def analyze_photos(folder: Path, rep: JobReporter) -> None:
    """Fases «Ingesta» y «Análisis» (cacheadas: con todo hecho, tardan segundos)."""
    from resumen.photos.analyze.pipeline import run_analyze
    from resumen.photos.ingest.pipeline import run_ingest

    with rep.phase("Ingesta"):
        run_ingest(folder, rep)
    with rep.phase("Análisis"):
        run_analyze(folder, rep)


def check_settings(st: Settings) -> None:
    cfg = load_config()
    if not st.music:
        raise UserError("Elige o sube una canción")
    check_song(st.music)
    check_option("la duración", st.duration, cfg["output"]["durations"])
    check_option("la plantilla", st.template, cfg["templates"])
    check_option("el formato", st.format, cfg["output"]["formats"])


def build_timeline(folder: Path, st: Settings, rep: Reporter | None = None) -> dict:
    from resumen.video.timeline.pipeline import run_timeline

    check_settings(st)
    return run_timeline(
        folder,
        st.music,
        st.duration,
        st.template,
        st.format,
        rep or Reporter(),
        title=st.title,
        subtitle=st.subtitle,
        name=st.name,
        outro=st.outro,
    )


def video_names(folder: Path) -> list[str]:
    """Los vídeos que pueden ser de esta carpeta. Exactos: «Roma_*» incluiría los de «Roma_2»."""
    cfg, key = load_config(), key_of(folder)
    return [f"{key}_{t}_{f}.mp4" for t in sorted(cfg["templates"]) for f in sorted(cfg["output"]["formats"])]


def videos(folder: Path) -> list[str]:
    return [name for name in video_names(folder) if (paths.OUTPUT / name).is_file()]
