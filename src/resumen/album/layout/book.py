"""El libro a medio montar: lo que comparten los pasos de `run_layout`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from resumen.album.crop.cache import CropCache
from resumen.album.geometry.spec import BookSpec
from resumen.album.texts.typesetter import Typesetter

from .elements import Builder, spread_doc
from .inputs import BookInputs


@dataclass
class Book:
    inp: BookInputs
    spec: BookSpec
    ts: Typesetter
    crops: CropCache
    photos: Builder
    log: Callable[[str], None]
    multi: bool  # varios destinos: los capítulos se numeran y llevan mapa propio
    spreads: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # elegidas que no han entrado
    reserves_used: list[str] = field(default_factory=list)

    @property
    def page(self) -> int:
        """La primera página del siguiente pliego."""
        return max(1, 2 * len(self.spreads))

    @property
    def maps_dir(self) -> Path:
        return self.inp.cache / "album_maps"

    def add(self, kind: str, pages, templates, elements: list[dict], **extra) -> None:
        self.spreads.append(spread_doc(len(self.spreads), kind, pages, templates, elements, **extra))

    def placed(self) -> list[dict]:
        """Las fotos puestas hasta ahora."""
        return [e for s in self.spreads for e in s["elements"] if e["type"] == "photo"]


def start_book(inp: BookInputs, spec: BookSpec, multi: bool, log: Callable[[str], None]) -> Book:
    crops = inp.crops()
    ts = Typesetter(inp.cfg["style"], spec.scale, inp.cfg.get("texts"))
    return Book(inp, spec, ts, crops, Builder(inp, spec, crops), log, multi)
