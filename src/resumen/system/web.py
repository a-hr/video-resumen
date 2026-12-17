"""Compilar la web (frontend/dist) cuando falta o ha cambiado."""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

from resumen.core.errors import UserError
from resumen.core.tools import run_tool

from . import node
from .node import FRONTEND

NOT_SOURCES = {"node_modules", "dist"}


def _sources(frontend: Path) -> Iterator[Path]:
    """De lo que sale la web: el código y la configuración de alrededor."""
    for p in frontend.iterdir():
        if p.is_dir() and p.name not in NOT_SOURCES:
            yield from (f for f in p.rglob("*") if f.is_file())
        elif p.suffix in (".json", ".ts", ".js", ".html"):
            yield p


def is_stale(frontend: Path = FRONTEND) -> bool:
    """¿Falta la web compilada, o es más vieja que su código?"""
    built = frontend / "dist" / "index.html"
    return not built.exists() or any(f.stat().st_mtime > built.stat().st_mtime for f in _sources(frontend))


def needs_install(frontend: Path = FRONTEND) -> bool:
    """¿Faltan las dependencias, o ha cambiado package-lock.json desde que se instalaron?"""
    installed = frontend / "node_modules" / ".package-lock.json"
    return not installed.exists() or (frontend / "package-lock.json").stat().st_mtime > installed.stat().st_mtime


def npm(*args: str) -> list[str]:
    return [shutil.which("npm") or "npm", "--prefix", str(FRONTEND), *args]  # con su ruta: en Windows es un .cmd


def _run(args: list[str], failed: str) -> None:
    done = run_tool(args)
    if done.returncode:
        raise UserError(f"{failed}:\n{(done.stdout + done.stderr).strip()[-2000:]}")


def install(say: Callable[[str], None]) -> None:
    """Dependencias de la web, si hacen falta."""
    if why := node.problem():
        raise UserError(f"Hace falta Node para preparar la web, pero {why}. Cómo instalarlo: `uv run resumen doctor`.")
    if needs_install():
        say("Instalando las dependencias de la web (solo la primera vez y cuando cambian)…")
        _run(npm("ci", "--no-fund", "--no-audit"), "No se han podido instalar las dependencias de la web")


def build(say: Callable[[str], None]) -> None:
    """Deja frontend/dist al día. Sin Node, vale la que ya hubiera."""
    if not is_stale():
        return
    if (why := node.problem()) and (FRONTEND / "dist" / "index.html").exists():
        say(f"[yellow]La web no está al día y no se puede compilar: Node {why}. Se abre la que había.[/]")
        return
    install(say)
    say("Preparando la web…")
    _run(npm("run", "build"), "No se ha podido compilar la web")
