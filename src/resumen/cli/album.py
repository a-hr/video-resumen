"""Álbum impreso: estructura, maqueta y PDF."""

from __future__ import annotations

import time
from pathlib import Path

import typer
from rich.markup import escape

from resumen.core import paths
from resumen.core.config import check_option, load_config
from resumen.core.errors import UserError
from resumen.core.progress import RichReporter, console
from resumen.photos.folders import ANALYSIS, in_cache

from . import photos
from .common import FolderArg, timed, write_schema

MAX_WARNINGS = 12  # en la terminal; todas están en album.html

app = typer.Typer(help="Álbum impreso (aparte del vídeo): estructura, curación y maqueta", no_args_is_help=True)

StyleOpt = typer.Option(None, "--style", "-s", help="Estilo del libro, que queda guardado (config: album.styles)")
WrapOpt = typer.Option(None, "--wrap/--no-wrap", help="Cubierta envolvente: contra + lomo + frontal")
SpineOpt = typer.Option(None, "--spine", min=1.0, max=80.0, help="Ancho del lomo en mm (implica --wrap)")
JpgOpt = typer.Option(False, "--jpg", help="Además, un JPG por pliego para ver o compartir")


def _require_analysis(folder: Path) -> None:
    if not in_cache(folder, *ANALYSIS):
        raise UserError(f'Falta el análisis de la carpeta: ejecuta antes `uv run resumen prepare "{folder}"`.')


@app.command("story")
def album_story(folder: Path = FolderArg):
    """Capítulos (ciudades), escenas (barrios) y fotos elegidas con reservas → story.json + story.html"""
    from resumen.album.story.pipeline import run_story
    from resumen.album.view.story import build_story_view

    _require_analysis(folder)
    with timed("Álbum · estructura", folder):
        doc = run_story(folder, RichReporter())
        _print_story(doc)
        console.print(f"  Vista: {build_story_view(folder)}")


def _print_story(doc: dict) -> None:
    s, b, trip = doc["stats"], doc["budget"], doc["trip"]
    console.print(
        f"  «{trip['title']}» · {trip['dates']} · {trip['days']} {'día' if trip['days'] == 1 else 'días'} · "
        f"{trip['km']:.0f} km entre escenas"
    )
    console.print(
        f"  {s['selected']} fotos elegidas (+{s['reserves']} reservas) de {s['candidates']} candidatas "
        f"({s['photos']} fotos) · {b['pages']} páginas · {s['chapters']} capítulos, {s['scenes']} escenas · "
        f"{s['outliers']} fuera del viaje"
    )
    for ch in doc["chapters"]:
        scenes = ", ".join(sc["name"] for sc in ch["scenes"] if not sc["generic"]) or "—"
        console.print(f"    {ch['name']} [dim]({ch['dates']}, {ch['spreads']} pliegos)[/]: {scenes}")


@app.command("layout")
def album_layout(
    folder: Path = FolderArg,
    fmt: str = typer.Option(None, "--format", "-f", help="Formato del libro (config: album.formats)"),
    story: bool = typer.Option(True, "--story/--no-story", help="Rehacer antes la estructura (story.json)"),
    style: str = StyleOpt,
):
    """Maqueta del álbum: pliegos, recortes, textos y mapas → album.json + album.html"""
    from resumen.album import service
    from resumen.album.view.book import write_album_view

    if fmt:  # antes de rehacer la estructura, que tarda
        check_option("el formato", fmt, load_config()["album"]["formats"])
    _require_analysis(folder)
    if style:
        service.set_style(folder, style)
    with timed("Álbum · maqueta", folder):
        stale = not in_cache(folder, "story.json", "album_features.json")
        doc = service.rebuild(folder, RichReporter(), story=story or stale, fmt=fmt)
        _print_layout(doc)
        console.print(f"  Vista: {write_album_view(doc, paths.cache_dir(folder) / 'album.html')}")


def _print_layout(doc: dict) -> None:
    st = doc["stats"]
    console.print(
        f"  «{doc['title']}» · {doc['format']['name']} · {doc['pages']} páginas · {len(doc['spreads'])} pliegos · "
        f"{st['photos']} fotos ({st['reserves_used']} reservas usadas, {st['skipped']} elegidas fuera)"
    )
    cropped = 100 * (1 - st["kept_mean"])
    console.print(f"  Recorte medio {cropped:.0f} % · ppp mínimos {st['dpi_min']:.0f} · coste {st['cost']:.1f}")
    for w in doc["warnings"][:MAX_WARNINGS]:
        console.print(f"  [yellow]Aviso:[/] {escape(w)}")
    if (more := len(doc["warnings"]) - MAX_WARNINGS) > 0:
        console.print(f"  [yellow]… y {more} avisos más (ver album.html)[/]")


@app.command("render")
def album_render(folder: Path = FolderArg, wrap: bool = WrapOpt, spine: float = SpineOpt, jpg: bool = JpgOpt):
    """PDF de imprenta desde album.json → output/<carpeta>_album_30x30.pdf + _cubierta.pdf"""
    from resumen.album.pdf.pipeline import run_render

    if not in_cache(folder, "album.json"):
        raise UserError(f'Falta la maqueta: ejecuta antes `uv run resumen album layout "{folder}"`.')
    with timed("Álbum · PDF", folder):
        doc = run_render(folder, RichReporter(), wrap, spine)
        _print_pdf(doc)
        if jpg:
            _export_jpg(folder, doc)
    if any(c["level"] == "error" for c in doc["checks"]):
        raise typer.Exit(1)


def _print_pdf(doc: dict) -> None:
    marks = {"error": "[red]✗[/]", "warning": "[yellow]Aviso:[/]", "ok": "[green]✓[/]"}
    for c in doc["checks"]:
        console.print(f"  {marks[c['level']]} {escape(c['message'])}")
    for f in doc["files"]:
        size = " × ".join(f"{v:g}" for v in f["size_mm"])
        console.print(f"  PDF: {paths.OUTPUT / f['name']} [dim]({f['kind']}, {size} mm, {f['bytes'] / 1e6:.0f} MB)[/]")
    if doc["spine_mm"]:
        console.print(f"  Lomo: {doc['spine_mm']:g} mm (pide a la imprenta el suyo y pásalo con --spine)")


def _export_jpg(folder: Path, doc: dict) -> None:
    from resumen.album.models import Album
    from resumen.album.pdf.spreads import export_spreads
    from resumen.core.jsonio import read_json

    cfg = load_config()["album"]["render"]
    inside = paths.OUTPUT / doc["files"][0]["name"]
    out = export_spreads(
        inside,
        Album.model_validate(read_json(paths.cache_dir(folder) / "album.json")),
        inside.with_name(f"{inside.stem}_pliegos"),
        cfg["spreads_dpi"],
        cfg["spreads_quality"],
        RichReporter(),
    )
    console.print(f"  Pliegos en JPG: {out[0].parent} ({len(out)})")


@app.command("make")
def album_make(
    folder: Path = FolderArg, wrap: bool = WrapOpt, spine: float = SpineOpt, jpg: bool = JpgOpt, style: str = StyleOpt
):
    """Todo de una vez: ingesta, análisis, estructura, maqueta y PDF."""
    if style:
        check_option("el estilo", style, load_config()["album"]["styles"])
    t0 = time.perf_counter()
    photos.ingest(folder)
    photos.analyze(folder)
    album_layout(folder, fmt=None, story=True, style=style)
    album_render(folder, wrap, spine, jpg)
    console.print(f"[bold green]Álbum listo en {time.perf_counter() - t0:.1f} s[/]")


@app.command("schema")
def album_schema(
    out: Path = typer.Option(
        paths.ROOT / "docs" / "album.schema.json", help="Dónde escribirlo", show_default="docs/album.schema.json"
    ),
):
    """Exporta el JSON Schema del contrato album.json (para otros motores de salida)."""
    from resumen.album.models import Album

    write_schema(Album, out)


@app.command("override")
def album_override(
    folder: Path = FolderArg,
    pin: list[str] = typer.Option([], "--pin", help="Fijar foto en el álbum (id, p. ej. IMG_1234)"),
    exclude: list[str] = typer.Option([], "--exclude", help="Excluir foto del álbum"),
    clear: list[str] = typer.Option([], "--clear", help="Soltar una foto fijada o excluida"),
    reset: bool = typer.Option(False, "--reset", help="Soltarlas todas"),
):
    """Fija o excluye fotos del álbum (aparte de las del vídeo; se aplica en el próximo `album layout`)."""
    from resumen.album.edits import Edits, load_edits, save_edits

    ed = load_edits(folder)
    chosen = photos.changed({} if reset else ed.photos, pin, exclude, clear)
    save_edits(folder, Edits.model_validate({**ed.model_dump(), "photos": chosen}))
    console.print(f"  Fijadas y excluidas en el álbum: {chosen or 'ninguna'}")
