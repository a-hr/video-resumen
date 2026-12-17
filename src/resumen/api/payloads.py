"""Respuestas del vídeo: los JSON de la caché con lo que usa la web y las imágenes por URL."""

from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException

from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache
from resumen.core.trips import key_of
from resumen.video.music.analysis import load_analysis
from resumen.video.music.sources import AudioTrack
from resumen.video.music.validate import AudioError

ITEM_FIELDS = ("id", "status", "position", "role", "moment", "override", "reasons", "score", "dup_group")
SELECTION_FIELDS = ("n_requested", "selected", "opener", "closer", "moments", "dup_groups", "stats")
SONG_FIELDS = ("duration", "energy_hz", "energy", "wave_hz", "wave", "intro_end")


def derived_url(path: str) -> str:
    """Dónde sirve la API un fichero de .cache/derived/."""
    return f"/api/derived/{Path(path).name}"


def selection_payload(folder: Path) -> dict:
    fc = folder_cache(folder)
    if not (fc / "selection.json").exists():
        raise HTTPException(404, "La carpeta aún no está analizada")
    sel = read_json(fc / "selection.json")
    assets = {a["id"]: a for a in read_json(fc / "assets.json")["assets"]}
    if any(it["id"] not in assets for it in sel["items"]):  # se quitaron fotos y el análisis no llegó al final
        raise HTTPException(404, "Las fotos de la carpeta han cambiado: vuelve a analizarla")
    feats = read_json(fc / "analysis.json")["features"]
    items = []
    for it in sel["items"]:
        a = assets[it["id"]]
        items.append(
            {
                **{k: it[k] for k in ITEM_FIELDS},
                "kind": a["kind"],
                "taken_at": a["taken_at"],
                "undated": a["undated"],
                "place": (a.get("place") or {}).get("city"),
                "width": a.get("width"),
                "height": a.get("height"),
                "faces": len(feats[it["id"]].get("faces", [])),
                "thumb": derived_url(a["thumb"]),
                "image": derived_url(a["work"]),
            }
        )
    return {
        "folder": key_of(folder),
        "warning": sel.get("warning"),
        **{k: sel[k] for k in SELECTION_FIELDS},
        "items": items,
    }


def timeline_summary(tl: dict) -> dict:
    return {
        "duration": tl["duration"],
        "shots": len(tl["shots"]),
        "tempo": tl["audio"]["tempo"],
        "start": tl["audio"]["start"],
        "song": tl["audio"]["title"],
        "notes": tl["notes"],
        "template": tl["template"],
        "format": tl["format"]["name"],
        "live": sum(s["media"]["type"] == "video" for s in tl["shots"]),
        "crossfades": sum(s["transition_in"]["type"] == "crossfade" for s in tl["shots"]),
    }


def timeline_payload(folder: Path) -> dict:
    """La timeline con sus miniaturas y la onda de la canción entera."""
    fc = folder_cache(folder)
    if not (fc / "timeline.json").exists():
        raise HTTPException(404, "Aún no hay timeline")
    tl = read_json(fc / "timeline.json")
    try:
        song = load_analysis(tl["audio"]["content_hash"])
    except AudioError as e:  # caché borrada a medias: se arregla volviendo a montarla
        raise HTTPException(404, str(e)) from e
    thumbs = {a["id"]: derived_url(a["thumb"]) for a in read_json(fc / "assets.json")["assets"]}
    used = {s["photo_id"] for s in tl["shots"]}
    return {
        "timeline": tl,
        "thumbs": {i: url for i, url in thumbs.items() if i in used},
        "song": {k: song[k] for k in SONG_FIELDS},
    }


def track_payload(t: AudioTrack) -> dict:
    return {"id": t.track_id, "title": t.title, "artist": t.artist, "duration": t.duration, "origin": t.origin}
