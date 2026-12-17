"""Álbum impreso: crearlo, editarlo, elegir maquetas y fotogramas, y exportar el PDF.

Cada respuesta de edición trae el estado completo, con las ediciones incluidas: para deshacer, la
web vuelve a enviar las de antes.
"""

from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse

from resumen.album import service
from resumen.album.edits import Edits
from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.jsonio import read_json
from resumen.core.locks import folder_lock
from resumen.core.paths import folder_cache
from resumen.core.trips import key_of
from resumen.photos.folders import ANALYSIS, in_cache

from ..album_payloads import album_state, web_photo
from ..deps import Folder, jobs, start_job
from ..payloads import derived_url
from ..schemas import AlternativesBody, EditBody, ExportBody
from ..work import analyze_photos

MAP_RE = re.compile(r"[0-9a-f]{16}\.svg")
FONT_RE = re.compile(r"[A-Za-z0-9\-\[\]]+\.ttf")

router = APIRouter(prefix="/api/album")


@router.get("/fonts/{filename}")
def get_font(filename: str) -> FileResponse:
    if not FONT_RE.fullmatch(filename) or not (paths.FONTS / filename).is_file():
        raise HTTPException(404, "No existe la fuente")
    return FileResponse(paths.FONTS / filename, media_type="font/ttf", headers={"Cache-Control": "max-age=86400"})


def built_album(folder: Folder) -> Path:
    if not service.is_built(folder):
        raise HTTPException(404, "El álbum aún no está creado")
    return folder


Book = Annotated[Path, Depends(built_album)]


def idle_album(folder: Book) -> Path:
    """Mientras se rehace entero, una edición partiría de un libro que va a cambiar."""
    if (job := jobs.running_for(key_of(folder))) and job.kind in ("analyze", "album"):
        raise HTTPException(409, "Espera a que termine el trabajo en marcha")
    return folder


IdleBook = Annotated[Path, Depends(idle_album)]


@router.get("/{name}")
def get_album(folder: Book) -> dict:
    with folder_lock(folder):
        service.refresh_old(folder)
        return album_state(folder)


@router.get("/{name}/maps/{filename}")
def get_map(folder: Folder, filename: str) -> FileResponse:
    """Plano de ciudad de una apertura (el nombre es el hash de lo que dibuja: no caduca)."""
    path = folder_cache(folder) / "album_maps" / filename
    if not MAP_RE.fullmatch(filename) or not path.is_file():
        raise HTTPException(404, "No existe ese plano")
    return FileResponse(path, media_type="image/svg+xml", headers={"Cache-Control": "max-age=31536000, immutable"})


@router.post("/{name}/build")
def build_album(folder: Folder) -> dict:
    """Crea el álbum (analiza antes la carpeta si hace falta). Conserva las ediciones que hubiera."""
    analyzed = in_cache(folder, *ANALYSIS)

    def work(rep) -> dict:
        if not analyzed:
            analyze_photos(folder, rep)
        with rep.phase("Álbum"), folder_lock(folder):
            service.rebuild(folder, rep)
        return {"folder": key_of(folder)}

    phases = [("Álbum", 1.0)] if analyzed else [("Ingesta", 0.4), ("Análisis", 0.45), ("Álbum", 0.15)]
    return start_job("album", folder, phases, work)


@router.post("/{name}/edit")
def edit_album(folder: IdleBook, body: EditBody) -> dict:
    with folder_lock(folder):
        service.edit(folder, body.ops)
        return album_state(folder)


@router.put("/{name}/edits")
def put_edits(folder: IdleBook, edits: Edits) -> dict:
    """Pone un documento de ediciones entero: deshacer y rehacer."""
    with folder_lock(folder):
        service.replace_edits(folder, edits)
        return album_state(folder)


@router.post("/{name}/alternatives")
def alternatives(folder: Book, body: AlternativesBody) -> dict:
    """«Otra maqueta»: composiciones de un pliego con esas fotos, la mejor primero."""
    from resumen.album.layout.alternatives import spread_alternatives

    with folder_lock(folder):
        got = spread_alternatives(folder, body.ids)
    for alt in got:
        for e in alt["photos"]:
            web_photo(e)
    return {"alternatives": got}


@router.get("/{name}/live/{photo_id}")
def live_frames(folder: Book, photo_id: str) -> dict:
    """Fotogramas de una Live Photo entre los que elegir, y los cuatro que se proponen como secuencia."""
    from resumen.album import live

    fc, cfg = folder_cache(folder), load_config()
    asset = next((a for a in read_json(fc / "assets.json")["assets"] if a["id"] == photo_id and a.get("video")), None)
    info = read_json(fc / "album_features.json")["features"].get(photo_id, {}).get("live")
    if asset is None or not info:
        raise HTTPException(404, "Esta foto no es una Live Photo")
    times = live.strip_times(info, asset["live"]["duration"], cfg["album"]["features"]["strip_frames"])
    try:
        with ThreadPoolExecutor(cfg["api"]["frame_threads"]) as pool:
            files = list(pool.map(lambda t: live.frame_file(asset, t, small=True), times))
    except live.FrameError as e:
        raise HTTPException(404, str(e)) from e
    return {
        "frames": [{"t": t, "url": derived_url(str(f))} for t, f in zip(times, files)],
        "sequence": live.suggested(info, times),
    }


@router.post("/{name}/export")
def export_album(folder: Book, body: ExportBody) -> dict:
    """PDF de imprenta (interior y cubierta) del álbum tal como está."""

    def work(rep) -> dict:
        from resumen.album.pdf.pipeline import run_render

        with folder_lock(folder):
            service.refresh_old(folder)
        with rep.phase("PDF"):
            doc = run_render(folder, rep, wrap=body.wrap, spine=body.spine_mm if body.wrap else None)
        return {"folder": key_of(folder), "files": doc["files"]}

    return start_job("pdf", folder, [("PDF", 1.0)], work)


@router.get("/{name}/files/{filename}")
def get_file(folder: Book, filename: str) -> FileResponse:
    """Descarga de los PDF del álbum: solo los que hizo el último `export` de esta carpeta."""
    p = folder_cache(folder) / "print.json"
    known = {f["name"] for f in read_json(p)["files"]} if p.exists() else set()
    if filename not in known or not (paths.OUTPUT / filename).is_file():
        raise HTTPException(404, "No existe el PDF")
    return FileResponse(paths.OUTPUT / filename, media_type="application/pdf", filename=filename)
