"""Etapa 3: música + timeline → .cache/<carpeta>/timeline.json

Flujo: canción (MusicSource) → análisis de beats (cacheado por hash) → tramo y planos
→ N → selección con N (barata, sin reanalizar fotos) → planos concretos → timeline.json.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.jsonio import write_json
from resumen.core.locks import folder_lock
from resumen.core.paths import cache_dir
from resumen.core.progress import Reporter
from resumen.photos.select.inputs import load_inputs, similarity
from resumen.photos.select.pipeline import run_select
from resumen.video.music.analysis import analyze_track
from resumen.video.music.sources import AudioTrack, resolve_track

from .models import SCHEMA, Timeline
from .plan import Plan, downbeats, make_plan, to_frame
from .shots import build_shots
from .texts import Texts, overlays, resolve_texts


def parse_duration(value: str | float | None, min_s: float) -> float | None:
    """Segundos pedidos, o None para la canción entera."""
    if value in (None, "full", "entera", "completa"):
        return None
    try:
        seconds = float(value)
    except ValueError:
        raise UserError(f"No entiendo la duración «{value}»: pon los segundos, o «full» (canción entera).") from None
    if not min_s <= seconds < float("inf"):
        raise UserError(f"La duración mínima del vídeo son {min_s:g} segundos.")
    return seconds


def _option(options: dict, name: str, what: str) -> dict:
    if name not in options:
        raise UserError(f"{what} «{name}» no existe. Hay: {', '.join(options)}.")
    return options[name]


def run_timeline(
    folder: Path | str,
    music: str,
    duration: str | int | None,
    template_name: str,
    fmt_name: str,
    rep: Reporter,
    title: str | None = None,
    subtitle: str | None = None,
    name: str | None = None,
    outro: str | None = None,
    seed: int = 0,
) -> dict:
    cfg = load_config()
    template = _option(cfg["templates"], template_name, "La plantilla")
    fmt = {"name": fmt_name, **_option(cfg["output"]["formats"], fmt_name, "El formato"), "fps": cfg["output"]["fps"]}
    target = parse_duration(duration, cfg["timeline"]["min_duration_s"])
    assets_doc, feats, embs, emb_index = load_inputs(folder)
    texts = resolve_texts(template, assets_doc, cfg["place_aliases"], title, subtitle, name, outro)

    with rep.stage("Canción y beats"):
        track = resolve_track(music)
        analysis = analyze_track(track, cfg["music"])

    with folder_lock(folder):  # selection.json y timeline.json van a juego
        with rep.stage("Plan de planos y N"):
            plan, sel = _plan_and_photos(folder, analysis, template_name, target, texts, cfg, rep)
        with rep.stage("Planos, encuadres y textos"):
            assets = {a["id"]: a for a in assets_doc["assets"]}
            sim, _ = similarity(embs, emb_index, cfg["selection"]["mmr_sim_floor"])
            shots = build_shots(cfg, template, fmt, analysis, plan, sel, assets, feats, sim, seed)
            beats = analysis["beats"]
            title_end = to_frame(beats[min(plan.start + texts.beats, plan.end)] - beats[plan.start], fmt["fps"])
            doc = {
                "schema": SCHEMA,
                "folder": sel["folder"],
                "template": template_name,
                "format": fmt,
                "seed": seed,
                "shots": shots,
                "texts": overlays(texts, title_end, shots, feats, fmt, cfg),
                "notes": plan.notes + ([sel["warning"]] if sel.get("warning") else []),
                "created": datetime.now().astimezone().isoformat(),
                **_song(track, analysis, plan, shots[-1]["end_frame"], fmt["fps"], cfg),
            }
            # Validar contra el contrato antes de escribir
            doc = Timeline.model_validate(doc).model_dump(by_alias=True)
        write_json(cache_dir(folder) / "timeline.json", doc)
    return doc


def _plan_and_photos(
    folder: Path | str,
    analysis: dict,
    template_name: str,
    target: float | None,
    texts: Texts,
    cfg: dict,
    rep: Reporter,
) -> tuple[Plan, dict]:
    """Los planos que pide la canción y las fotos para llenarlos."""

    def plan_for(max_shots: int | None) -> Plan:
        return make_plan(
            analysis,
            cfg["templates"][template_name],
            target,
            cfg["music"],
            cfg["timeline"],
            max_shots,
            first_min_beats=texts.first_beats,
            last_min_beats=texts.last_beats,
        )

    plan = plan_for(None)
    sel = run_select(folder, plan.n, rep, template=template_name)
    for _ in range(3):  # menos fotos válidas que planos: alargar planos y volver a elegir
        if len(sel["selected"]) >= plan.n:
            break
        plan = plan_for(len(sel["selected"]))
        sel = run_select(folder, plan.n, rep, template=template_name)
    if len(sel["selected"]) < plan.n:
        raise UserError(
            f"Solo hay {len(sel['selected'])} fotos válidas para {plan.n} planos: "
            "pide un vídeo más corto o fija más fotos."
        )
    return plan, sel


def _song(track: AudioTrack, analysis: dict, plan: Plan, frames: int, fps: int, cfg: dict) -> dict:
    """Lo que la timeline toma de la canción: duración, fundidos, beats y energía del tramo."""
    beats, hz, mcfg = analysis["beats"], analysis["energy_hz"], cfg["music"]
    t0, t1 = beats[plan.start], beats[plan.end]
    duration = round(frames / fps, 4)
    return {
        "duration": duration,
        "frames": frames,
        "fade_in": cfg["timeline"]["fade_in_s"],
        "fade_out": mcfg["fade_out_s"],
        "audio": {
            "path": track.path,
            "title": track.title,
            "artist": track.artist,
            "origin": track.origin,
            "content_hash": track.content_hash,
            "start": round(t0, 4),
            "duration": duration,
            "fade_in": mcfg["fade_in_s"] if t0 > 0.5 else 0.0,
            "fade_out": mcfg["fade_out_s"],
            "tempo": analysis["tempo"],
        },
        "beats": [round(b - t0, 4) for b in beats[plan.start : plan.end + 1]],
        "downbeats": [round(beats[i] - t0, 4) for i in downbeats(analysis) if plan.start <= i <= plan.end],
        "energy_hz": hz,
        "energy": analysis["energy"][int(t0 * hz) : int(t1 * hz) + 1],
    }
