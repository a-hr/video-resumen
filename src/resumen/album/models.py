"""Contrato de album.json (esquema `resumen.album/1`).

Es lo único que necesita un motor de salida (PDF, vista HTML, web): pliegos con
elementos ya colocados en milímetros, recortes resueltos, textos con su tipografía y mapas
como geometría vectorial. Cambiar de motor no debe tocar nada anterior.

Convenciones (ver también `geometry.spec`):
- Rectángulos de elementos en **mm, coordenadas de pliego**: página izquierda x ∈ [0, W],
  derecha x ∈ [W, 2W], lomo en x = W; origen arriba a la izquierda. Pueden salirse del
  corte hasta el sangrado (fotos a sangre).
- `crop` = [x, y, w, h] **normalizado** (0–1) sobre la imagen original ya orientada.
- Tamaños de letra en puntos tipográficos (pt); colores en hex.
- Geometría de mapas en mm **relativa al rectángulo del mapa**.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

SCHEMA = "resumen.album/1"

Rect = tuple[float, float, float, float]
Point = tuple[float, float]
Quad = tuple[Point, Point, Point, Point]  # esquinas del marco sobre la imagen: ↖ ↗ ↘ ↙ (normalizadas)
Edge = Literal["top", "bottom", "outer", "inner"]


class Margins(BaseModel):
    top: float
    bottom: float
    outer: float
    inner: float


class Format(BaseModel):
    name: str
    width_mm: float = Field(description="Una página, a corte")
    height_mm: float
    bleed_mm: float
    safe_mm: float
    fold_mm: float
    dpi_target: int
    dpi_min: int
    gutter_mm: float
    margins: Margins
    columns: int
    rows: int


class FontRef(BaseModel):
    key: str  # serif | serif_italic | sans | sans_bold
    family: str
    path: str  # relativa al proyecto
    variable: bool = False  # fuente variable (eje wght)


class Style(BaseModel):
    name: str = "clasico"  # clave de album.styles en config.yaml
    paper: str
    ink: str
    muted: str
    fonts: list[FontRef]


class ImageRef(BaseModel):
    original: str  # fichero original (para imprimir)
    work: str  # derivado sRGB 2560 px (vistas)
    thumb: str  # miniatura 512 px
    width: int  # px del original ya orientado
    height: int


def image_doc(asset: Mapping[str, Any]) -> dict[str, Any]:
    """`ImageRef` de una foto de assets.json (o de un fotograma puesto en su lugar)."""
    return {
        "original": asset["image"],
        "work": asset["work"],
        "thumb": asset["thumb"],
        "width": int(asset["width"]),
        "height": int(asset["height"]),
    }


class LiveFrame(BaseModel):
    """Un fotograma de una secuencia: ocupa parte del marco de su foto."""

    t: float  # segundos desde el principio del clip
    rect: Rect
    image: ImageRef
    crop: Rect
    dpi: float


class PhotoElement(BaseModel):
    type: Literal["photo"] = "photo"
    id: str
    pages: list[int]  # páginas que toca (2 si va a doble página)
    rect: Rect  # marco visible (mm, pliego); puede incluir sangrado
    photo_id: str
    image: ImageRef
    crop: Rect  # ventana normalizada sobre la imagen orientada
    quad: Quad | None = None  # encuadre girado: manda sobre `crop`, que solo lo envuelve
    fit: Literal["cover", "contain"] = "cover"
    bleed: list[Edge] = []  # bordes que van a sangre
    size: Literal["hero", "large", "medium", "small"] = "medium"
    role: Literal["cover", "hero", "body", "closer"] = "body"
    scene: str | None = None  # id de escena de story.json
    dpi: float  # resolución efectiva impresa
    kept: float  # fracción de la foto que se ve (1 = entera)
    crop_manual: bool = False  # encuadre puesto a mano
    live_t: float | None = None  # la imagen es este instante de la Live Photo
    frames: list[LiveFrame] = []  # secuencia: se dibujan estos en vez de `image`
    warnings: list[str] = []

    def pieces(self) -> list[PhotoElement]:
        """Lo que hay que dibujar: la foto, o los fotogramas de su secuencia como fotos sueltas."""
        if not self.frames:
            return [self]
        return [
            self.model_copy(
                update={
                    "id": f"{self.id}-{k}",
                    "rect": f.rect,
                    "image": f.image,
                    "crop": f.crop,
                    "quad": None,
                    "dpi": f.dpi,
                    "frames": [],
                }
            )
            for k, f in enumerate(self.frames)
        ]


class TextElement(BaseModel):
    type: Literal["text"] = "text"
    id: str
    pages: list[int]
    rect: Rect  # caja del texto (mm, pliego)
    text: str  # ya en mayúsculas si case = upper
    style: Literal[
        "title",
        "title_dates",
        "title_route",
        "chapter_number",
        "chapter_title",
        "chapter_dates",
        "chapter_places",
        "scene",
        "caption",
        "colophon",
        "summary",
    ]
    font: str  # clave de Style.fonts
    weight: int | None = None  # para fuentes variables
    size_pt: float
    line_height: float = 1.2  # × size_pt
    tracking: float = 0.0  # espaciado entre letras, en em
    align: Literal["left", "center", "right"] = "left"
    valign: Literal["top", "middle", "bottom"] = "top"
    color: str


class MapPoint(BaseModel):
    x: float
    y: float
    r: float  # radio en mm
    emphasis: bool = False

    @property
    def halo(self) -> float:
        """Cerco (mm) del color del fondo, que lo separa de una ruta que pase cerca."""
        return min(0.3, self.r * 0.5) / 2


class MapLabel(BaseModel):
    x: float  # punto de anclaje (línea base)
    y: float
    text: str
    anchor: Literal["start", "middle", "end"] = "start"
    size_pt: float
    font: str = "sans"
    weight: int | None = None
    color: str | None = None


class CityBase(BaseModel):
    """Plano de la ciudad detrás de la ruta (`citymap`). Las capas van en ficheros aparte: pesan."""

    rect: Rect  # mm, pliego; puede llegar al sangrado
    svg: str  # para las vistas
    data: str  # capas en mm, para el PDF
    ground: str  # color del suelo: halo de puntos y rótulos


class MapElement(BaseModel):
    type: Literal["map"] = "map"
    id: str
    pages: list[int]
    rect: Rect  # caja del mapa (mm, pliego)
    polylines: list[list[tuple[float, float]]] = []  # mm relativos al rect
    points: list[MapPoint] = []
    labels: list[MapLabel] = []  # color None = Style.ink
    stroke: str  # color de la ruta
    stroke_mm: float = 0.35
    dash_mm: tuple[float, float] | None = (1.2, 1.0)
    fill: str  # color de los puntos
    # Tierra firme, detrás de todo: anillos en mm relativos al rect. Llenan la página hasta el
    # sangrado (se salen del rect) y hay que recortarlos a ella; relleno par-impar.
    land: list[list[tuple[float, float]]] = []
    land_fill: str = "#f3f0ea"
    land_stroke: str = "#d9d3c7"
    land_stroke_mm: float = 0.15
    base: CityBase | None = None
    halo_mm: float = 0.0  # cerco de los rótulos sobre el plano


Element = Annotated[PhotoElement | TextElement | MapElement, Field(discriminator="type")]


class EditableText(BaseModel):
    """Un texto del pliego que el usuario puede cambiar (para la web; el motor de salida lo ignora)."""

    key: str  # clave en album_overrides.json → texts
    kind: Literal["title", "dates", "chapter", "scene", "caption"]
    page: int
    value: str  # lo que se ve ("" = sin texto)
    auto: str = ""  # lo que pondría la maqueta sola


class Spread(BaseModel):
    index: int
    kind: Literal["title", "front", "opening", "body", "closing"]
    pages: tuple[int | None, int | None]  # (izquierda, derecha); None = sin página
    chapter: str | None = None  # id de capítulo de story.json
    scenes: list[str] = []
    templates: list[str | None]  # [izquierda, derecha] (None si no hay página) o
    # [plantilla de pliego] (una sola entrada)
    cost: float = 0.0
    cost_detail: dict[str, float] = {}
    locked: bool = False  # pliego fijado por el usuario
    texts: list[EditableText] = []
    elements: list[Element]


class Cover(BaseModel):
    photo_id: str
    image: ImageRef
    crop: Rect  # para la portada (página entera a sangre)
    quad: Quad | None = None
    dpi: float = 0.0
    kept: float = 1.0
    title: str
    subtitle: str | None = None


class Album(BaseModel):
    schema_: str = Field(SCHEMA, alias="schema")
    folder: str
    name: str
    created: str
    format: Format
    pages: int
    style: Style
    title: str
    dates: str | None = None
    cover: Cover | None = None
    spreads: list[Spread]
    stats: dict = {}
    warnings: list[str] = []
    timings: dict[str, float] = {}

    model_config = {"populate_by_name": True}
