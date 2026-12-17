"""El equipo y el arranque: `resumen doctor` y `resumen serve`."""

from __future__ import annotations

import typer
from rich.markup import escape
from rich.table import Table

from resumen.core.config import load_config
from resumen.core.progress import console

MARKS = {"ok": "[green]✓[/]", "info": "[blue]·[/]", "warning": "[yellow]![/]", "error": "[red]✗[/]"}


def doctor():
    """Comprueba que este equipo tiene todo lo necesario y dice cómo instalar lo que falte."""
    from resumen.system.doctor import run_checks

    with console.status("Comprobando el equipo…"):
        checks = list(run_checks())
    table = Table(box=None, show_header=False, padding=(0, 1))
    for c in checks:
        fix = f"\n[bold]→ {escape(c.fix)}[/]" if c.fix else ""
        table.add_row(MARKS[c.level], c.name, escape(c.detail) + fix)
    console.print(table)
    if any(c.level == "error" for c in checks):
        console.print("\n[red]Falta algo imprescindible:[/] instálalo y vuelve a probar.")
        raise typer.Exit(1)
    console.print("\n[green]Todo listo.[/] Arranca la app con [bold]uv run resumen serve --open[/]")


def serve(
    port: int = typer.Option(None, "--port", "-p", min=1024, max=65535, help="Puerto (config: api.port)"),
    open_browser: bool = typer.Option(False, "--open", help="Abrir el navegador cuando esté lista"),
    dev: bool = typer.Option(False, "--dev", help="Para programar: API y web se recargan al guardar"),
):
    """Arranca la app, solo para este equipo. La primera vez prepara también la web."""
    from resumen.system import server

    cfg = load_config()["api"]
    if dev:
        server.serve_dev(port or cfg["port"], cfg["web_port"], open_browser, console.print)
    else:
        server.serve(port or cfg["port"], open_browser, console.print)


def register(app: typer.Typer) -> None:
    for command in (doctor, serve):
        app.command()(command)
