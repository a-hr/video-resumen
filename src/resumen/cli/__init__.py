"""Órdenes de `resumen`: una por etapa, y las que lo hacen todo de una vez."""

from __future__ import annotations

import typer

from . import album, music, photos, system, video
from .common import ExplainErrors

app = typer.Typer(
    cls=ExplainErrors, help="Vídeo-resumen y álbum impreso de tus viajes", no_args_is_help=True, add_completion=False
)


@app.callback()
def main() -> None:
    """Cada etapa lee el JSON de la anterior en .cache/<carpeta>/."""


system.register(app)
photos.register(app)
video.register(app)
app.add_typer(music.app, name="music")
app.add_typer(album.app, name="album")
