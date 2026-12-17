"""De fotos elegidas y planos sobre beats a planos concretos: orden, medio, encuadre y entrada."""

from __future__ import annotations

import random

from resumen.core.color import clip_color
from resumen.photos.select.scoring import visible_faces
from resumen.photos.select.selection import Similarity

from .framing import decide_fit, faces_focus, kenburns, static_window
from .live import live_window, place_live_in_energy
from .plan import Plan, energy_at, relative_energy, segment_energy_scale, shot_frames
from .transitions import transitions


def _energies(analysis: dict, plan: Plan) -> list[float]:
    """Energía de cada plano (0–1) respecto al tramo usado de la canción."""
    beats = analysis["beats"]
    scale = segment_energy_scale(analysis, beats[plan.start], beats[plan.end])
    return [round(relative_energy(energy_at(analysis, beats[a], beats[b]), scale), 3) for a, b in plan.shots]


def _media(asset: dict, motion: dict | None, seconds: float, cfg: dict) -> dict:
    """El clip, si la foto se mueve (`motion`) y da para el plano; si no, la imagen fija."""
    image = {"type": "image", "path": asset["work"], "width": asset["width"], "height": asset["height"]}
    if motion is None:
        return image
    info, lcfg = asset["live"], cfg["live"]
    window = live_window(
        info["duration"],
        seconds,
        motion.get("curve", []),
        cfg["analysis"]["motion_fps"],
        lcfg["min_speed"],
        lcfg["end_margin_s"],
    )
    if window is None:
        return image
    clip_in, clip_out, speed = window
    return {
        "type": "video",
        "path": asset["video"],
        "width": info["width"],
        "height": info["height"],
        "still": asset["work"],
        "clip_in": clip_in,
        "clip_out": clip_out,
        "speed": speed,
        "rotation": info.get("rotation", 0),
        "color": clip_color(info),
    }


def build_shots(
    cfg: dict,
    template: dict,
    fmt: dict,
    analysis: dict,
    plan: Plan,
    sel: dict,
    assets: dict,
    feats: dict,
    sim: Similarity,
    seed: int,
) -> list[dict]:
    """Los planos de la timeline, en orden."""
    items = {it["id"]: it for it in sel["items"]}
    order = sel["selected"][: plan.n]
    motion = {
        i: feats[i]["motion"]
        for i in order
        if assets[i]["kind"] == "live" and (feats[i].get("motion") or {}).get("motion", 0) >= cfg["live"]["min_motion"]
    }
    energies = _energies(analysis, plan)
    order = place_live_in_energy(
        order,
        energies,
        set(motion),
        {i: items[i]["moment"] for i in order if items[i]["moment"] is not None},
        {sel["opener"], sel["closer"]} - {None},
        sim,
        cfg["selection"]["adjacent_max_cos"],
    )
    fps = fmt["fps"]
    frames = shot_frames(analysis, plan, fps)
    entries = transitions(
        [items[i]["moment"] for i in order],
        [(b - a) / fps for a, b in frames],
        template["transitions"],
        cfg["timeline"],
        analysis["beat_period"],
    )
    size = fmt["width"], fmt["height"]
    zoom_in = None
    shots = []
    for k, (i, (start, end), (first_beat, last_beat)) in enumerate(zip(order, frames, plan.shots)):
        asset = assets[i]
        rng = random.Random(f"{seed}|{asset['image']}")
        focus = faces_focus(visible_faces(feats[i].get("faces", []), cfg["faces"]["min_area"]))
        media = _media(asset, motion.get(i), (end - start) / fps, cfg)
        fit = decide_fit(media["width"], media["height"], *size, cfg["timeline"]["min_visible"])
        if media["type"] == "image":
            zoom_in = _next_zoom(rng, zoom_in, cfg["timeline"]["alternate_zoom"])
            window = kenburns(
                rng, media["width"], media["height"], *size, fit, focus, tuple(template["kenburns_zoom"]), zoom_in
            )
        else:
            window = static_window(media["width"], media["height"], *size, fit, focus)
        shots.append(
            {
                "index": k,
                "photo_id": i,
                "role": items[i]["role"] or "body",
                "moment": items[i]["moment"],
                "start": round(start / fps, 4),
                "end": round(end / fps, 4),
                "start_frame": start,
                "end_frame": end,
                "beats": last_beat - first_beat,
                "energy": energies[k],
                "media": media,
                "fit": fit,
                "focus": focus,
                "kenburns": window,
                "transition_in": entries[k],
            }
        )
    return shots


def _next_zoom(rng: random.Random, previous: bool | None, alternate: float) -> bool:
    """¿Acercar (o alejar)? Alternar da ritmo; a veces se repite para no ser mecánico."""
    if previous is None:
        return rng.random() < 0.6
    return not previous if rng.random() < alternate else previous
