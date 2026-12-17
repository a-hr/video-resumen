"""Canciones: listar, subir y analizar."""

from __future__ import annotations

import time
from pathlib import Path

import typer
from rich.markup import escape

from resumen.core import paths
from resumen.core.progress import console

app = typer.Typer(help="Canciones: listar, subir y analizar", no_args_is_help=True)


@app.command("list")
def music_list():
    """Canciones disponibles (music/ y subidas)."""
    from resumen.video.music.sources import LocalFolderSource, UserUploadSource

    tracks = [*(LocalFolderSource().list() if paths.MUSIC.is_dir() else []), *UserUploadSource().list()]
    for t in tracks:
        console.print(f"  [bold]{escape(t.track_id)}[/]  {escape(t.title)} · {t.duration:.0f} s")
    if not tracks:
        console.print("  No hay canciones: copia alguna en music/ o súbela con `uv run resumen music add <fichero>`.")


@app.command("add")
def music_add(path: Path = typer.Argument(..., help="Fichero MP3, M4A/AAC o WAV", exists=True, dir_okay=False)):
    """Sube una canción propia (valida formato y duración; se guarda en .cache/uploads/)."""
    from resumen.video.music.analysis import add_song

    t, _ = add_song(path)
    console.print(f"  [green]✓[/] {escape(t.title)} · {t.duration:.0f} s → usa [bold]--music {t.track_id}[/]")


@app.command("analyze")
def music_analyze(music: str = typer.Argument(..., help="Parte de su nombre en music/, o el id de `music list`")):
    """Tempo, beats, energía e intro de una canción (cacheado por hash del contenido)."""
    from resumen.core.config import load_config
    from resumen.video.music.analysis import analyze_track
    from resumen.video.music.sources import resolve_track

    t0 = time.perf_counter()
    t = resolve_track(music)
    a = analyze_track(t, load_config()["music"])
    console.print(
        f"  {escape(t.title)}: {a['duration']:.0f} s · {a['tempo']:.0f} BPM · {len(a['beats'])} beats · "
        f"intro hasta {a['intro_end']:.1f} s · [bold]{time.perf_counter() - t0:.1f} s[/]"
    )
