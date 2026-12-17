"""De qué fotos parte el álbum: las de la carpeta, filtradas, puntuadas y con lo que ha pedido el usuario."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from resumen.album.edits.document import Edits, load_edits
from resumen.album.features import run_album_features
from resumen.core.config import load_config
from resumen.core.progress import Reporter
from resumen.photos.select.inputs import candidate_pool, evaluate, load_inputs

from .curate import shot_type
from .manual import manual_selection


@dataclass(frozen=True)
class Candidates:
    cfg: dict
    pages_cfg: dict  # `album.pages`, con el nº de páginas puesto a mano si lo hay
    assets_doc: dict
    edits: Edits
    manual: list[str] | None  # las fotos elegidas a mano (None = modo automático)
    overrides: dict[str, str]
    reasons: dict[str, list[dict]]  # por qué se descarta cada foto (vacío = vale)
    scores: dict[str, dict]
    dup_groups: list[dict]
    dup_of: dict[str, int]
    pool: list[dict]  # las que pueden ir en el libro, en orden cronológico
    embeddings: np.ndarray
    emb_index: dict[str, int]

    @property
    def assets(self) -> list[dict]:
        return self.assets_doc["assets"]


def load_candidates(folder: Path | str, rep: Reporter) -> Candidates:
    cfg = load_config()
    album_feats = run_album_features(folder, rep)["features"]
    assets_doc, feats, embeddings, emb_index = load_inputs(folder)
    assets = assets_doc["assets"]
    edits = load_edits(folder)
    manual = manual_selection(edits)
    if manual is None:
        overrides: dict[str, str] = dict(edits.photos)
    else:
        # En modo manual no hay descartes del usuario (lo que no está elegido, simplemente no está):
        # así la estructura del viaje no cambia al quitar o poner fotos.
        known = {a["id"] for a in assets}
        overrides = dict.fromkeys((i for i in manual if i in known), "pinned")
    with rep.stage("Filtros, duplicados y puntuación"):
        reasons, scores, dup_groups, dup_of = evaluate(assets, feats, embeddings, emb_index, cfg, overrides)

    curation = cfg["album"]["curation"]
    by_id = {a["id"]: a for a in assets}
    pool = [
        {
            **it,
            "megapixels": by_id[it["id"]]["width"] * by_id[it["id"]]["height"] / 1e6,
            "shot": shot_type(it["scene"], it["faces"], it["people"], curation),
            "sequence": album_feats[it["id"]].get("live", {}).get("motion", 0.0) >= curation["sequence_motion"],
        }
        for it in candidate_pool(assets, feats, scores, reasons, overrides)
    ]
    pages_cfg = cfg["album"]["pages"]
    return Candidates(
        cfg=cfg,
        pages_cfg={**pages_cfg, "auto": False, "default": edits.pages} if edits.pages else pages_cfg,
        assets_doc=assets_doc,
        edits=edits,
        manual=manual,
        overrides=overrides,
        reasons=reasons,
        scores=scores,
        dup_groups=dup_groups,
        dup_of=dup_of,
        pool=pool,
        embeddings=embeddings,
        emb_index=emb_index,
    )
