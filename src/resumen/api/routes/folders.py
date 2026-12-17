"""Configuración, carpetas de fotos y su análisis."""

from __future__ import annotations

from fastapi import APIRouter

from resumen.album.service import is_built
from resumen.core.config import load_config
from resumen.core.locks import folder_lock
from resumen.core.trips import key_of, name_of
from resumen.photos.folders import count_photos, in_cache, photo_folders

from ..deps import Folder, jobs, start_job
from ..work import analyze_photos, videos

router = APIRouter(prefix="/api")


@router.get("/config")
def get_config() -> dict:
    cfg = load_config()
    return {
        "templates": [
            {"id": k, "label": v.get("label", k), "title": v.get("title"), "outro": v.get("outro")}
            for k, v in cfg["templates"].items()
        ],
        "formats": list(cfg["output"]["formats"]),
        "durations": [str(d) for d in cfg["output"]["durations"]],
        "dev_local_music": cfg["api"]["dev_local_music"],
        "max_upload_mb": cfg["music"]["max_upload_mb"],
        "min_duration_s": cfg["music"]["min_duration_s"],
    }


@router.get("/folders")
def get_folders() -> list[dict]:
    out = []
    for p in photo_folders():
        key = key_of(p)
        job = jobs.running_for(key)
        out.append(
            {
                "name": key,  # el de las URL; el que se enseña es `title`
                "title": name_of(p),
                "photos": count_photos(p),
                "analyzed": in_cache(p, "selection.json"),
                "has_album": is_built(p),
                "videos": videos(p),
                "job": job.snapshot() if job else None,
            }
        )
    return out


@router.post("/folders/{name}/analyze")
def analyze_folder(folder: Folder) -> dict:
    def work(rep) -> dict:
        from resumen.photos.select.pipeline import run_select

        analyze_photos(folder, rep)
        with rep.phase("Selección"), folder_lock(folder):
            run_select(folder, None, rep)
        return {"folder": key_of(folder)}

    return start_job("analyze", folder, [("Ingesta", 0.45), ("Análisis", 0.5), ("Selección", 0.05)], work)
