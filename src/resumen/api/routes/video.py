"""Vídeo-resumen: selección, timeline y render."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from resumen.core import paths
from resumen.core.jsonio import read_json
from resumen.core.locks import folder_lock
from resumen.core.paths import folder_cache
from resumen.core.progress import Reporter
from resumen.core.trips import key_of

from ..deps import AnalyzedFolder, Folder, start_job
from ..payloads import selection_payload, timeline_payload, timeline_summary
from ..schemas import OverrideBody, Settings
from ..work import build_timeline, check_settings, video_names

router = APIRouter(prefix="/api/folders/{name}")


@router.get("/selection")
def get_selection(folder: Folder) -> dict:
    return selection_payload(folder)


@router.post("/overrides")
def set_override(folder: AnalyzedFolder, body: OverrideBody) -> dict:
    """Fija, excluye o suelta una foto. Con canción elegida, cuántas entran lo dice la timeline: se rehace."""
    from resumen.photos.select.overrides import load_overrides, save_overrides
    from resumen.photos.select.pipeline import run_select

    with folder_lock(folder):
        overrides = load_overrides(folder)
        if body.state:
            overrides[body.id] = body.state
        else:
            overrides.pop(body.id, None)
        save_overrides(folder, overrides)
        timeline = None
        if body.settings and body.settings.music:
            timeline = timeline_summary(build_timeline(folder, body.settings))
        else:
            run_select(folder, None, Reporter())
        return {"selection": selection_payload(folder), "timeline": timeline}


@router.post("/timeline")
def post_timeline(folder: AnalyzedFolder, settings: Settings) -> dict:
    with folder_lock(folder):
        timeline = build_timeline(folder, settings)
        return {"timeline": timeline_summary(timeline), "selection": selection_payload(folder)}


@router.get("/timeline")
def get_timeline(folder: Folder) -> dict:
    return timeline_payload(folder)


@router.post("/render")
def render_video(folder: AnalyzedFolder, settings: Settings) -> dict:
    check_settings(settings)

    def work(rep) -> dict:
        from resumen.video.render.ffmpeg import probe_output
        from resumen.video.render.pipeline import run_render

        with rep.phase("Timeline"), folder_lock(folder):
            build_timeline(folder, settings, rep)
            timeline = read_json(folder_cache(folder) / "timeline.json")
        # Con su propia timeline: mientras tanto se puede seguir cambiando la de la carpeta
        out = run_render(folder, rep, timeline=timeline)
        info = probe_output(out)["format"]
        return {
            "video": f"/api/folders/{quote(key_of(folder), safe='')}/videos/{quote(out.name)}",
            "filename": out.name,
            "duration": float(info["duration"]),
            "size": int(info["size"]),
        }

    phases = [("Timeline", 0.03), ("Segmentos", 0.6), ("Montaje", 0.33), ("Audio", 0.04)]
    return start_job("render", folder, phases, work)


@router.get("/videos/{filename}")
def get_video(folder: Folder, filename: str, download: bool = False) -> FileResponse:
    if filename not in video_names(folder):
        raise HTTPException(400, "Nombre de vídeo no válido")
    path = paths.OUTPUT / filename
    if not path.is_file():
        raise HTTPException(404, "El vídeo no existe")
    return FileResponse(path, media_type="video/mp4", filename=filename if download else None)
