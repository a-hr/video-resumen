"""Etapa 2a: análisis (caro, cacheado) → .cache/<carpeta>/analysis.json + embeddings.npz

Solo extrae features en bruto. Filtros, duplicados, puntuación y selección son baratos
y viven en `photos.select`, para poder probar otros umbrales sin volver a analizar.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from resumen.core.cache import FeatureCache
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.files import atomic_path
from resumen.core.jsonio import read_json, write_json
from resumen.core.locks import folder_lock
from resumen.core.parallel import process_pool, workers
from resumen.core.paths import absolute, folder_cache, typed
from resumen.core.progress import Reporter

from .clip import Clip, clip_version, text_embeddings, zero_shot
from .image_features import FACES_VERSION, QUALITY_VERSION, analyze_image, init_worker
from .laion import laion_head
from .models import model_path
from .motion import MOTION_VERSION, ClipError, live_motion


class _LazyClip:
    """CLIP, cargado la primera vez que hace falta."""

    def __init__(self, cfg: dict, rep: Reporter):
        self.cfg, self.rep = cfg, rep
        self.clip: Clip | None = None

    def __call__(self) -> Clip:
        if self.clip is None:
            with self.rep.stage("Cargar CLIP"):
                self.clip = Clip(self.cfg, self.rep.info)
        return self.clip


def run_analyze(folder: Path | str, rep: Reporter) -> dict:
    cfg = load_config()
    acfg = cfg["analysis"]
    fc = folder_cache(folder)
    if not (fc / "assets.json").exists():
        raise UserError(f"Antes de analizar «{fc.name}» hay que leerla: `uv run resumen ingest {typed(folder)}`.")
    assets_doc = read_json(fc / "assets.json")
    assets = assets_doc["assets"]
    if not assets:
        raise UserError(f"En «{fc.name}» no hay fotos que se puedan leer (valen HEIC, JPG y PNG).")
    cache = FeatureCache()
    get_clip = _LazyClip(acfg, rep)

    feats: dict[str, dict] = {a["id"]: {} for a in assets}
    _quality_and_faces(assets, feats, cache, cfg, rep)
    _live_motion(assets, feats, cache, acfg, rep)
    embs = _image_embeddings(assets, cache, acfg, get_clip, rep)
    with rep.stage("Zero-shot CLIP"):
        prompts = cfg["prompts"]
        text_emb = {
            k: text_embeddings(list(v.values()) if isinstance(v, dict) else v, acfg, cache, get_clip)
            for k, v in prompts.items()
        }
        laion = _laion(acfg, rep)
        for a, z in zip(assets, zero_shot(embs, prompts, text_emb, laion)):
            feats[a["id"]]["clip"] = z

    doc = {
        "folder": assets_doc["folder"],
        "clip_model": clip_version(acfg),
        "laion_aesthetic": laion is not None,
        "features": feats,
        "timings": dict(rep.timings),
    }
    with folder_lock(folder):
        with atomic_path(fc / "embeddings.npz") as tmp:
            np.savez(tmp, ids=np.array([a["id"] for a in assets]), emb=embs)
        write_json(fc / "analysis.json", doc)
    return doc


def _quality_and_faces(assets: list[dict], feats: dict, cache: FeatureCache, cfg: dict, rep: Reporter) -> None:
    """Calidad técnica, pHash y caras, en procesos paralelos."""
    versions = {"quality": QUALITY_VERSION, "faces": FACES_VERSION}
    todo = []
    for a in assets:
        hits = {name: cache.get(a["key"], name, ver) for name, ver in versions.items()}
        feats[a["id"]].update({name: hit[0] for name, hit in hits.items() if hit})
        if not all(hits.values()):
            todo.append((a, not hits["quality"], not hits["faces"]))
    with rep.stage(f"Calidad y caras ({len(todo)} nuevas de {len(assets)})"):
        if not todo:
            return
        init = (str(model_path("yunet")), cfg["analysis"]["face_score_threshold"])
        with process_pool(cfg["ingest"]["workers"], init_worker, init) as pool:
            futs = {
                pool.submit(analyze_image, str(absolute(a["work"])), str(absolute(a["thumb"])), quality, faces): a
                for a, quality, faces in todo
            }
            for fut in rep.track(as_completed(futs), len(futs), "Calidad y caras"):
                a = futs[fut]
                for name, value in fut.result().items():
                    cache.put(a["key"], name, versions[name], value)
                    feats[a["id"]][name] = value


def _live_motion(assets: list[dict], feats: dict, cache: FeatureCache, acfg: dict, rep: Reporter) -> None:
    """Movimiento de las Live Photos (ffmpeg aparte: bastan hilos)."""
    lives = [a for a in assets if a["video"]]
    pending = []
    for a in lives:
        if hit := cache.get(a["video_key"], "motion", MOTION_VERSION):
            feats[a["id"]]["motion"] = hit[0]
        else:
            pending.append(a)
    with (
        rep.stage(f"Movimiento de Live Photos ({len(pending)} nuevas de {len(lives)})"),
        ThreadPoolExecutor(workers(acfg["motion_workers"])) as pool,
    ):
        futs = {pool.submit(live_motion, str(absolute(a["video"])), acfg["motion_fps"]): a for a in pending}
        for fut in rep.track(as_completed(futs), len(futs), "Movimiento"):
            a = futs[fut]
            try:
                feats[a["id"]]["motion"] = fut.result()
            except ClipError:  # sin movimiento medido se usa como foto fija
                rep.info(f"El clip de {a['id']} está dañado: se usará solo la foto.")
            else:
                cache.put(a["video_key"], "motion", MOTION_VERSION, feats[a["id"]]["motion"])


def _image_embeddings(
    assets: list[dict], cache: FeatureCache, acfg: dict, get_clip: _LazyClip, rep: Reporter
) -> np.ndarray:
    """Embeddings CLIP, uno por fila y en el orden de `assets`."""
    version = clip_version(acfg)
    embs = {a["id"]: cache.get_array(a["key"], "clip", version) for a in assets}
    missing = [a for a in assets if embs[a["id"]] is None]
    with rep.stage(f"Embeddings CLIP ({len(missing)} nuevos de {len(assets)})"):
        if missing:
            size = acfg["batch_size"]
            clip = get_clip()
            batches = clip.embed_images([str(absolute(a["thumb"])) for a in missing], size)
            n_batches = (len(missing) + size - 1) // size
            for i, batch in enumerate(rep.track(batches, n_batches, f"CLIP ({clip.device})")):
                for a, e in zip(missing[i * size : (i + 1) * size], batch):
                    cache.put_array(a["key"], "clip", version, e)
                    embs[a["id"]] = e
    return np.stack([embs[a["id"]] for a in assets]).astype(np.float32)


def _laion(acfg: dict, rep: Reporter) -> tuple[np.ndarray, float] | None:
    """La cabeza estética; sin ella se sigue, pero avisando: la selección sale algo distinta."""
    if not acfg["laion_aesthetic"]:
        return None
    try:
        return laion_head()
    except UserError as e:
        rep.info(f"La belleza de las fotos se valora solo con CLIP, y puede que elija otras. {e}")
        return None
