"""Candidatas: filtros, duplicados y puntuación."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from resumen.core.errors import UserError
from resumen.core.jsonio import read_json
from resumen.core.locks import folder_lock
from resumen.core.paths import cache_dir, typed
from resumen.core.trips import given_name

from .dedup import group_duplicates
from .filters import hard_filters, reason
from .scoring import get_scorer
from .selection import Similarity


def load_inputs(folder: Path | str) -> tuple[dict, dict[str, dict], np.ndarray, dict[str, int]]:
    """assets.json, features de analysis.json y embeddings CLIP (matriz + índice por id).

    El primero lleva además `trip_name`, el nombre que el usuario le ha puesto al viaje (o None):
    no se guarda con las fotos para que cambiarlo no obligue a volver a leerlas.
    """
    fc = cache_dir(folder)
    files = fc / "assets.json", fc / "analysis.json", fc / "embeddings.npz"
    if not all(f.exists() for f in files):
        raise UserError(f"«{fc.name}» aún no está analizada: `uv run resumen prepare {typed(folder)}`.")
    with folder_lock(folder):  # los tres van a juego: que no los cambie un análisis a medio leer
        assets_doc, feats = read_json(files[0]), read_json(files[1])["features"]
        with np.load(files[2]) as npz:
            ids, embs = npz["ids"], npz["emb"]
    emb_index = {str(i): k for k, i in enumerate(ids)}
    if any(a["id"] not in feats or a["id"] not in emb_index for a in assets_doc["assets"]):
        raise UserError(
            f"Hay fotos nuevas en «{fc.name}»: vuelve a analizarla (`uv run resumen analyze {typed(folder)}`)."
        )
    return {**assets_doc, "trip_name": given_name(folder)}, feats, embs, emb_index


def similarity(embs: np.ndarray, emb_index: dict[str, int], floor: float) -> tuple[Similarity, Similarity]:
    """(coseno CLIP entre dos fotos, el mismo reescalado para MMR: 0 = claramente distintas)."""

    def sim(a: str, b: str) -> float:
        return float(embs[emb_index[a]] @ embs[emb_index[b]])

    def div(a: str, b: str) -> float:
        return max(0.0, (sim(a, b) - floor) / (1 - floor))

    return sim, div


def candidate_pool(
    assets: list[dict], feats: dict[str, dict], scores: dict, reasons: dict, overrides: dict[str, str]
) -> list[dict]:
    """Fotos que pueden salir (las que pasan los filtros y las fijadas), en orden cronológico."""
    pool = []
    for a in assets:
        i, state = a["id"], overrides.get(a["id"])
        if state != "pinned" and (reasons[i] or state == "excluded"):
            continue
        pool.append(
            {
                "id": i,
                "ts": a["ts"],
                "taken_at": a["taken_at"],
                "gps": a["gps"],
                "place": a.get("place"),
                "undated": a["undated"],
                "pinned": state == "pinned",
                "total": scores[i]["total"],
                "people": scores[i]["people"],
                "faces": scores[i]["faces"],
                "scene": feats[i]["clip"]["scene"],
            }
        )
    return pool


def evaluate(
    assets: list[dict],
    feats: dict[str, dict],
    embs: np.ndarray,
    emb_index: dict[str, int],
    cfg: dict,
    overrides: dict[str, str],
) -> tuple[dict, dict, list[dict], dict[str, int]]:
    """Filtros duros, puntuación y grupos de duplicados (lo común a vídeo y álbum).

    Devuelve (motivos de descarte por id, puntuaciones por id, grupos, grupo de cada foto).
    """
    reasons = hard_filters(assets, feats, cfg)
    scores = get_scorer(cfg).score(assets, feats)

    ids = [a["id"] for a in assets]
    groups_idx = group_duplicates(
        [a["ts"] for a in assets],
        np.stack([embs[emb_index[i]] for i in ids]),
        [feats[i]["quality"]["phash"] for i in ids],
        cfg["dedup"],
    )
    dup_groups = []
    for gi, g in enumerate(groups_idx):
        members = [ids[k] for k in g]
        ok = [m for m in members if not reasons[m] and overrides.get(m) != "excluded"]
        kept = max(ok, key=lambda m: (scores[m]["total"], m)) if ok else None
        for m in members:
            if m != kept and kept is not None:
                reasons[m].append(reason("duplicate", f"grupo {gi + 1}, se queda {kept}"))
        dup_groups.append({"id": gi + 1, "members": members, "kept": kept})
    dup_of = {m: g["id"] for g in dup_groups for m in g["members"]}

    for i, state in overrides.items():
        if state == "excluded" and i in reasons:
            reasons[i].insert(0, reason("excluded"))
    return reasons, scores, dup_groups, dup_of
