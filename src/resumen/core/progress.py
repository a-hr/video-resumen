"""Progreso y tiempos de las tareas largas.

Las etapas reciben un Reporter. La CLI usa RichReporter; la web, otro que reenvía los
eventos por SSE.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from typing import TypeVar

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn

T = TypeVar("T")
console = Console()


class Reporter:
    """Interfaz mínima. on_event recibe (etapa, fracción 0–1, mensaje)."""

    def __init__(self, on_event: Callable[[str, float, str], None] | None = None):
        self.on_event = on_event or (lambda *a: None)
        self.timings: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        self.on_event(name, 0.0, "inicio")
        yield
        self.timings[name] = round(time.perf_counter() - t0, 2)
        self.on_event(name, 1.0, f"{self.timings[name]:.1f} s")

    def track(self, items: Iterable[T], total: int, desc: str) -> Iterator[T]:
        for i, item in enumerate(items, 1):
            yield item
            self.on_event(desc, i / max(total, 1), f"{i}/{total}")

    def info(self, msg: str) -> None:
        self.on_event("info", -1, msg)


class RichReporter(Reporter):
    def __init__(self):
        super().__init__()

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        t0 = time.perf_counter()
        yield
        dt = time.perf_counter() - t0
        self.timings[name] = round(dt, 2)
        console.print(f"  [green]✓[/] {name} [dim]({dt:.1f} s)[/]")

    def track(self, items: Iterable[T], total: int, desc: str) -> Iterator[T]:
        if total == 0:
            return
        with Progress(
            TextColumn(f"  {desc}"),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            console=console,
            transient=True,
        ) as prog:
            task = prog.add_task(desc, total=total)
            for item in items:
                yield item
                prog.advance(task)

    def info(self, msg: str) -> None:
        console.print(f"  {msg}")
