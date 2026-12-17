"""Etapas comunes: leer la carpeta, analizarla y elegir las fotos del vídeo."""

from __future__ import annotations

import time
from pathlib import Path

import typer

from resumen.core.errors import UserError
from resumen.core.progress import RichReporter, console
from resumen.photos.folders import in_cache

from .common import FolderArg, timed


def ingest(folder: Path = FolderArg):
    """Etapa 1: inventario, Live Photos, EXIF y derivados → assets.json"""
    from resumen.photos.ingest.pipeline import run_ingest

    with timed("Ingesta", folder):
        s = run_ingest(folder, RichReporter())["stats"]
        console.print(
            f"  {s['photos']} fotos ({s['live']} Live Photos, {s['undated']} sin fecha EXIF, "
            f"{s['with_gps']} con GPS) · {s['ignored']} ignorados"
        )


def analyze(folder: Path = FolderArg):
    """Etapa 2a: calidad, caras, movimiento y CLIP (cacheado) → analysis.json"""
    from resumen.photos.analyze.pipeline import run_analyze

    with timed("Análisis", folder):
        doc = run_analyze(folder, RichReporter())
        console.print(f"  {len(doc['features'])} fotos analizadas")


def select(
    folder: Path = FolderArg,
    n: int = typer.Option(None, "--n", help="Número de planos (por defecto selection.default_n)"),
):
    """Etapa 2b: filtros, duplicados, puntuación y selección → selection.json"""
    from resumen.photos.select.pipeline import run_select

    with timed("Selección", folder):
        doc = run_select(folder, n, RichReporter())
        s = doc["stats"]
        console.print(
            f"  {s['selected']}/{doc['n_requested']} planos de {s['candidates']} candidatas "
            f"({s['photos']} fotos) · descartes: {s['discarded_by'] or 'ninguno'} · "
            f"{s['dup_groups']} grupos de duplicados · {len(doc['moments'])} momentos"
        )
        if doc.get("warning"):
            console.print(f"  [yellow]⚠ {doc['warning']}[/]")


def sheet(folder: Path = FolderArg):
    """Hoja de contactos en HTML: seleccionadas, descartes con su motivo y duplicados."""
    from resumen.photos.select.contact_sheet import build_contact_sheet

    if not in_cache(folder, "selection.json"):
        raise UserError(f'Falta la selección: ejecuta antes `uv run resumen prepare "{folder}"`.')
    out = build_contact_sheet(folder)
    console.print(f"  Hoja de contactos: [link={out.as_uri()}]{out}[/link]")


def prepare(
    folder: Path = FolderArg,
    n: int = typer.Option(None, "--n", help="Número de planos"),
):
    """Ingesta + análisis + selección + hoja de contactos, de una vez."""
    t0 = time.perf_counter()
    ingest(folder)
    analyze(folder)
    select(folder, n)
    sheet(folder)
    console.print(f"[bold green]Listo en {time.perf_counter() - t0:.1f} s[/]")


def override(
    folder: Path = FolderArg,
    pin: list[str] = typer.Option([], "--pin", help="Fijar foto (id, p. ej. IMG_1234)"),
    exclude: list[str] = typer.Option([], "--exclude", help="Excluir foto"),
    clear: list[str] = typer.Option([], "--clear", help="Soltar una foto fijada o excluida"),
    reset: bool = typer.Option(False, "--reset", help="Soltarlas todas"),
):
    """Fija o excluye fotos del vídeo (se aplica en el próximo `select`)."""
    from resumen.photos.select.overrides import load_overrides, save_overrides

    photos = changed({} if reset else load_overrides(folder), pin, exclude, clear)
    save_overrides(folder, photos)
    console.print(f"  Fijadas y excluidas: {photos or 'ninguna'}")


def changed(photos: dict[str, str], pin: list[str], exclude: list[str], clear: list[str]) -> dict[str, str]:
    """Las fotos fijadas y excluidas, con los cambios que pide la orden."""
    new = {**photos, **dict.fromkeys(pin, "pinned"), **dict.fromkeys(exclude, "excluded")}
    return {i: state for i, state in new.items() if i not in clear}


def register(app: typer.Typer) -> None:
    for command in (ingest, analyze, select, sheet, prepare, override):
        app.command()(command)
