"""Datos de entrada y plan resultante."""

from __future__ import annotations

from dataclasses import dataclass

from resumen.album.crop.window import Crop
from resumen.album.geometry.spec import Rect, Side


@dataclass(frozen=True)
class PhotoIn:
    id: str
    scene: str  # id de escena de story.json ("2.3")
    ts: float  # para ordenar (ya vienen ordenadas)
    value: float  # 0–1: importancia (mejores → huecos grandes)
    must: bool  # elegida (True) o reserva (False)
    pinned: bool  # fijada por el usuario: nunca se salta
    aspect: float  # ancho/alto de la foto orientada
    lab: tuple[float, float, float] | None  # color medio (album_features palette.lab)
    label_scene: bool  # su escena lleva rótulo (cabecera) cuando empieza en una página


@dataclass(frozen=True)
class Lock:
    """Pliego fijado por el usuario: maquetas y, por página, las fotos en el orden de los huecos."""

    templates: tuple[str, ...]  # (izquierda, derecha) o (de pliego,)
    pages: tuple[tuple[str, ...], ...]

    @property
    def ids(self) -> tuple[str, ...]:
        return tuple(i for p in self.pages for i in p)


@dataclass(frozen=True)
class Placement:
    photo: str
    slot: int  # índice del hueco en la maqueta
    rect: Rect  # marco visible en mm, coordenadas de pliego (en contain, el de fit_contain)
    crop: Crop
    dpi: float
    size: str
    fit: str
    bleed: tuple[str, ...]  # Slot.edges (orden fijo, reproducible)
    pages: tuple[int, ...]  # páginas que toca


@dataclass
class PagePlan:
    page: int
    side: Side
    template: str | None  # maqueta de página; None si la página es parte de una de pliego
    placements: list[Placement]
    scene_starts: list[str]  # escenas cuya primera foto colocada está en esta página (en orden)
    header: Rect | None  # caja de cabecera (mm de página) o None
    footer: Rect | None  # caja de pie (mm de página) o None


@dataclass
class SpreadPlan:
    pages: tuple[int, int]
    template: str | None  # maqueta de pliego, si la hay
    page_plans: list[PagePlan]  # siempre dos (izquierda, derecha)
    cost: float
    cost_detail: dict[str, float]


@dataclass
class ChapterPlan:
    spreads: list[SpreadPlan]
    skipped: list[str]  # elegidas que no entraron
    reserves_used: list[str]
    cost: float


class Infeasible(ValueError):
    """La programación dinámica no encontró ningún camino (`paginate` prueba entonces su plan B)."""
