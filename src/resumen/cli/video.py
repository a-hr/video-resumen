"""Vídeo-resumen: timeline y render."""

from __future__ import annotations

import time
from pathlib import Path

import typer

from resumen.core import paths
from resumen.core.config import check_option, load_config
from resumen.core.errors import UserError
from resumen.core.progress import RichReporter, console

from .common import FolderArg, timed, write_schema
from .photos import analyze, ingest

MusicOpt = typer.Option(..., "--music", "-m", help="Canción: parte de su nombre en music/, o el id de `music list`")
DurationOpt = typer.Option("60", "--duration", "-d", help="Segundos, o full (la canción entera)")
TemplateOpt = typer.Option("vacaciones", "--template", "-t", help="vacaciones | felicitacion (config: templates)")
FormatOpt = typer.Option("vertical", "--format", "-f", help="vertical | horizontal (config: output.formats)")
TitleOpt = typer.Option(None, help="Título (por defecto: automático según plantilla)")
SubtitleOpt = typer.Option(None, help="Subtítulo (por defecto: fechas)")
NameOpt = typer.Option(None, help="Nombre para la felicitación")
OutroOpt = typer.Option(None, help="Texto de cierre")


def timeline(
    folder: Path = FolderArg,
    music: str = MusicOpt,
    duration: str = DurationOpt,
    template: str = TemplateOpt,
    fmt: str = FormatOpt,
    title: str = TitleOpt,
    subtitle: str = SubtitleOpt,
    name: str = NameOpt,
    outro: str = OutroOpt,
    seed: int = typer.Option(0, help="Semilla del Ken Burns"),
):
    """Etapa 3: beats de la canción → N → selección → timeline.json (+ vista HTML)."""
    from resumen.photos.select.contact_sheet import build_contact_sheet
    from resumen.video.timeline.pipeline import run_timeline
    from resumen.video.timeline.view import build_timeline_view

    check_montage(music, duration, template, fmt)
    with timed("Timeline", folder):
        texts = {"title": title, "subtitle": subtitle, "name": name, "outro": outro}
        doc = run_timeline(folder, music, duration, template, fmt, RichReporter(), **texts, seed=seed)
        lives = sum(s["media"]["type"] == "video" for s in doc["shots"])
        fades = sum(s["transition_in"]["type"] == "crossfade" for s in doc["shots"])
        console.print(
            f"  {template} · {fmt} · «{doc['audio']['title']}» desde {doc['audio']['start']:.1f} s · "
            f"{doc['audio']['tempo']:.0f} BPM · {doc['duration']:.2f} s · "
            f"N={len(doc['shots'])} planos ({lives} en movimiento, {fades} fundidos)"
        )
        for note in doc["notes"]:
            console.print(f"  [yellow]⚠ {note}[/]")
        out = build_timeline_view(folder)
        build_contact_sheet(folder)  # la selección cambió con la nueva N
        console.print(f"  Vista: {out}")


def check_montage(music: str, duration: str, template: str, fmt: str) -> None:
    """Antes de empezar: si algo no vale, mejor saberlo sin esperar al análisis."""
    from resumen.video.music.sources import resolve_track
    from resumen.video.timeline.pipeline import parse_duration

    cfg = load_config()
    check_option("la plantilla", template, cfg["templates"])
    check_option("el formato", fmt, cfg["output"]["formats"])
    parse_duration(duration, cfg["timeline"]["min_duration_s"])
    resolve_track(music)


def render(
    folder: Path = FolderArg,
    workers: int = typer.Option(None, help="Segmentos en paralelo (por defecto render.workers)"),
):
    """Etapa 4: timeline.json → output/<carpeta>_<plantilla>_<formato>.mp4"""
    from resumen.photos.folders import in_cache
    from resumen.video.render.ffmpeg import probe_output
    from resumen.video.render.pipeline import run_render

    if not in_cache(folder, "timeline.json"):
        raise UserError(f'Falta la timeline: ejecuta antes `uv run resumen timeline "{folder}" -m <canción>`.')
    with timed("Render", folder):
        out = run_render(folder, RichReporter(), workers)
        info = probe_output(out)
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        console.print(
            f"  {v['codec_name']} {v['width']}×{v['height']} {v['pix_fmt']} {v['r_frame_rate']} fps "
            f"({v.get('color_space')}/{v.get('color_range')}) · {a['codec_name']} {a['sample_rate']} Hz · "
            f"{float(info['format']['duration']):.2f} s · {int(info['format']['size']) / 1e6:.1f} MB"
        )
        console.print(f"  [bold green]{out}[/]")


def make(
    folder: Path = FolderArg,
    music: str = MusicOpt,
    duration: str = DurationOpt,
    template: str = TemplateOpt,
    fmt: str = FormatOpt,
    title: str = TitleOpt,
    subtitle: str = SubtitleOpt,
    name: str = NameOpt,
    outro: str = OutroOpt,
):
    """Todo de una vez: ingesta + análisis (cacheados) + timeline + render."""
    check_montage(music, duration, template, fmt)
    t0 = time.perf_counter()
    ingest(folder)
    analyze(folder)
    timeline(folder, music, duration, template, fmt, title, subtitle, name, outro, seed=0)
    render(folder, None)
    console.print(f"[bold green]Vídeo listo en {time.perf_counter() - t0:.1f} s[/]")


def schema(
    out: Path = typer.Option(
        paths.ROOT / "docs" / "timeline.schema.json", help="Dónde escribirlo", show_default="docs/timeline.schema.json"
    ),
):
    """Exporta el JSON Schema del contrato timeline.json (para otros motores de render)."""
    from resumen.video.timeline.models import Timeline

    write_schema(Timeline, out)


def register(app: typer.Typer) -> None:
    for command in (timeline, render, make, schema):
        app.command()(command)
