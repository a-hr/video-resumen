"""Contrato de timeline.json (esquema `resumen.timeline/1`).

Es lo único que necesita un motor de render: rutas de medios, tiempos en segundos y
fotogramas, encuadres ya resueltos para el formato de salida, transiciones, textos y
audio. Cambiar de motor (FFmpeg hoy, Remotion mañana) no debe tocar nada anterior.

Convenciones:
- Tiempos en segundos desde el inicio del vídeo; `*_frame` = round(t × fps).
- Rectángulos normalizados [x, y, w, h] sobre la imagen ya orientada (0–1).
- Un crossfade de duración d se centra en el corte: el plano anterior se prolonga d/2
  y el siguiente empieza d/2 antes (el motor debe tener medio margen de material).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SCHEMA = "resumen.timeline/1"

Rect = tuple[float, float, float, float]


class OutputFormat(BaseModel):
    name: str
    width: int
    height: int
    fps: int


class Audio(BaseModel):
    path: str
    title: str
    artist: str | None = None
    origin: str  # local | upload | catalog | ai
    content_hash: str
    start: float = Field(description="Segundo de la canción donde empieza el vídeo")
    duration: float
    fade_in: float
    fade_out: float
    tempo: float


class ColorInfo(BaseModel):
    range: str | None = None  # pc (completo) | tv (limitado)
    primaries: str | None = None
    transfer: str | None = None
    matrix: str | None = None  # matriz YUV del clip (bt709, smpte170m, bt2020nc…)
    hdr: str | None = None  # hlg | pq | dolby_vision | None


class Media(BaseModel):
    type: Literal["image", "video"]
    path: str  # imagen de trabajo (sRGB, orientada) o clip .MOV
    width: int
    height: int
    still: str | None = None  # para vídeo: la foto fija asociada
    clip_in: float | None = None  # para vídeo: segundos dentro del clip
    clip_out: float | None = None
    speed: float = 1.0  # <1 = cámara lenta para llenar el plano
    rotation: int = 0
    color: ColorInfo | None = None


class KenBurns(BaseModel):
    start: Rect  # ventana visible al principio del plano
    end: Rect  # … y al final
    easing: Literal["linear", "ease_in_out"] = "ease_in_out"


class Transition(BaseModel):
    type: Literal["cut", "crossfade"] = "cut"
    duration: float = 0.0


class Shot(BaseModel):
    index: int
    photo_id: str
    role: Literal["opener", "body", "closer"]
    moment: int | None
    start: float
    end: float
    start_frame: int
    end_frame: int
    beats: int
    energy: float
    media: Media
    fit: Literal["cover", "blur_pad"]  # blur_pad = foto centrada sobre ella misma desenfocada
    kenburns: KenBurns
    focus: tuple[float, float] | None = None
    transition_in: Transition = Transition()


class TextOverlay(BaseModel):
    kind: Literal["title", "outro"]
    text: str
    subtitle: str | None = None
    start: float
    end: float
    start_frame: int
    end_frame: int
    position: Literal["center", "upper", "lower"] = "center"  # elegida para no tapar caras


class Timeline(BaseModel):
    schema_: str = Field(SCHEMA, alias="schema")
    folder: str
    template: str
    format: OutputFormat
    duration: float
    frames: int
    seed: int
    fade_in: float  # fundido desde negro del vídeo
    fade_out: float  # fundido a negro (acompaña al de audio)
    audio: Audio
    beats: list[float]  # beats del tramo, relativos al inicio del vídeo
    downbeats: list[float]
    energy_hz: int
    energy: list[float]  # energía del tramo (0–1)
    shots: list[Shot]
    texts: list[TextOverlay]
    notes: list[str] = []
    created: str

    model_config = {"populate_by_name": True}
