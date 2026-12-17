"""Lo que comparten las órdenes: la carpeta, los errores, los tiempos y los esquemas."""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import typer
from pydantic import BaseModel
from rich.markup import escape
from typer.core import TyperGroup

from resumen.core.errors import UserError
from resumen.core.paths import absolute, cache_dir
from resumen.core.progress import console


class ExplainErrors(TyperGroup):
    """Los errores que el usuario puede arreglar, en una línea y con código 1; los demás, con su traza."""

    def main(self, *args, **kwargs):
        for stream in (sys.stdout, sys.stderr):  # consolas de Windows sin UTF-8: «?» en vez de fallar por un «✓»
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(errors="replace")
        return super().main(*args, **kwargs)

    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except UserError as e:
            console.print(f"  [red]✗ {escape(str(e))}[/]", soft_wrap=True)  # rutas y órdenes, enteras para copiarlas
            raise typer.Exit(1) from None


def _real_folder(folder: Path) -> Path:
    """La misma carpeta con su nombre exacto en el disco: de él sale el de su caché.

    Al teclear «samples/malaga» en un disco que no distingue mayúsculas, o con las tildes
    compuestas de otra forma, se abriría una segunda caché para las mismas fotos.
    """
    full = absolute(folder)
    if not full.is_dir():
        if cache_dir(folder).is_dir():  # p. ej. en un disco sin conectar: lo ya analizado se puede seguir usando
            return folder
        raise UserError(f"No existe la carpeta {full}. Pon las fotos en samples/<nombre del viaje>.")
    names = {p.name: p for p in full.parent.iterdir()}
    if full.name not in names:
        folder = next((folder.with_name(p.name) for p in names.values() if p.is_dir() and p.samefile(full)), folder)
    cache_dir(folder)  # rechaza los nombres que la app se reserva
    return folder


FolderArg = typer.Argument(..., help="Carpeta de fotos, p. ej. samples/Oporto", callback=_real_folder)


@contextmanager
def timed(title: str, folder: Path) -> Iterator[None]:
    """Título de la etapa y, al acabar, lo que ha tardado."""
    t0 = time.perf_counter()
    console.print(f"[bold]{title}[/] {escape(str(folder))}")
    yield
    console.print(f"  [bold]{time.perf_counter() - t0:.1f} s[/]")


def write_schema(model: type[BaseModel], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(schema_text(model), encoding="utf-8")
    console.print(f"  Esquema: {out}")


def schema_text(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(by_alias=True), indent=2, ensure_ascii=False) + "\n"
