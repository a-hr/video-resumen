"""Selección completa: candidatas → N planos → selection.json."""

from __future__ import annotations

import copy
from collections import Counter
from datetime import datetime
from pathlib import Path

from resumen.core.config import load_config
from resumen.core.dates import MONTHS_SHORT
from resumen.core.errors import UserError
from resumen.core.jsonio import write_json
from resumen.core.locks import folder_lock
from resumen.core.paths import cache_dir
from resumen.core.progress import Reporter

from .inputs import candidate_pool, evaluate, load_inputs, similarity
from .overrides import load_overrides
from .selection import choose


def _moment_label(items: list[dict]) -> str:
    a, b = datetime.fromisoformat(items[0]["taken_at"]), datetime.fromisoformat(items[-1]["taken_at"])
    day = f"{a.day} {MONTHS_SHORT[a.month - 1]}"
    places = Counter(it["place"]["city"] for it in items if it.get("place"))
    place = f" · {places.most_common(1)[0][0]}" if places else ""
    return f"{day} · {a:%H:%M}–{b:%H:%M}{place}"


def config_for(template: str | None) -> dict:
    """Config con lo que la plantilla cambia de la selección (pesos, apertura, cierre)."""
    cfg = copy.deepcopy(load_config())
    t = cfg["templates"].get(template or "", {})
    if t.get("weights"):
        cfg["scoring"]["weights"] = {**cfg["scoring"]["weights"], **t["weights"]}
    cfg["selection"].update(t.get("selection") or {})
    return cfg


def run_select(folder: Path | str, n: int | None, rep: Reporter, template: str | None = None) -> dict:
    cfg = config_for(template)
    if n is not None and n < 1:
        raise UserError("El vídeo necesita al menos un plano.")
    n = n or cfg["selection"]["default_n"]
    with folder_lock(folder):
        assets_doc, feats, embs, emb_index = load_inputs(folder)
        assets = assets_doc["assets"]
        overrides = load_overrides(folder)
        with rep.stage("Filtros, duplicados y puntuación"):
            reasons, scores, dup_groups, dup_of = evaluate(assets, feats, embs, emb_index, cfg, overrides)
        with rep.stage("Selección por momentos (MMR)"):
            pool = candidate_pool(assets, feats, scores, reasons, overrides)
            sim, div = similarity(embs, emb_index, cfg["selection"]["mmr_sim_floor"])
            result = choose(pool, n, cfg, sim, div)

        order = result["order"]
        for i in order:
            if overrides.get(i) == "pinned":
                reasons[i] = []  # entra aunque tuviera motivos para descartarla
        doc = {
            "folder": assets_doc["folder"],
            "name": assets_doc["name"],
            "created": datetime.now().astimezone().isoformat(),
            "n_requested": n,
            "n_selected": len(order),
            "scorer": cfg["scoring"]["scorer"],
            "template": template,
            "weights": cfg["scoring"]["weights"],
            "selected": order,
            "opener": result["opener"],
            "closer": result["closer"],
            "similar_fill": result["similar_fill"],
            "moments": _moments(result["moments"], pool),
            "dup_groups": dup_groups,
            "items": _items(assets, feats, scores, reasons, dup_of, overrides, result),
            "stats": {
                "photos": len(assets),
                "candidates": len(pool),
                "selected": len(order),
                "discarded_by": dict(Counter(r["code"] for rs in reasons.values() for r in rs[:1])),
                "dup_groups": len(dup_groups),
            },
            "timings": dict(rep.timings),
        }
        if len(order) < n:
            doc["warning"] = f"Solo hay {len(order)} fotos válidas para {n} planos pedidos"
        write_json(cache_dir(folder) / "selection.json", doc)
    return doc


def _moments(moments: list[dict], pool: list[dict]) -> list[dict]:
    by_id = {it["id"]: it for it in pool}
    out = []
    for k, m in enumerate(moments):
        items = [by_id[i] for i in m["items"]]
        out.append(
            {
                "id": k,
                "label": _moment_label(items),
                "n_candidates": len(items),
                "quota": m["quota"],
                "start": items[0]["taken_at"],
                "end": items[-1]["taken_at"],
            }
        )
    return out


def _items(
    assets: list[dict],
    feats: dict[str, dict],
    scores: dict,
    reasons: dict[str, list[dict]],
    dup_of: dict[str, int],
    overrides: dict[str, str],
    result: dict,
) -> list[dict]:
    """Cada foto de la carpeta, con lo que ha sido de ella y por qué."""
    position = {i: k for k, i in enumerate(result["order"])}
    roles = {result["opener"]: "opener", result["closer"]: "closer"}
    out = []
    for i in (a["id"] for a in assets):
        chosen = i in position
        clip = feats[i]["clip"]
        out.append(
            {
                "id": i,
                "status": "selected" if chosen else "discarded" if reasons[i] else "candidate",
                "position": position.get(i),
                "role": roles.get(i, "body") if chosen else None,
                "moment": result["moment_of"].get(i),
                "override": overrides.get(i),
                "reasons": reasons[i],
                "score": scores[i],
                "dup_group": dup_of.get(i),
                "scene": clip["scene"],
                "junk_prob": clip["junk_prob"],
            }
        )
    return out
