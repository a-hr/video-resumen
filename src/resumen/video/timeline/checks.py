"""Comprobación de que los cortes caen en un beat."""

from __future__ import annotations


def check_cuts(tl: dict) -> dict:
    """¿Cada corte cae en un beat (al fotograma) y la duración total cuadra?"""
    fps = tl["format"]["fps"]
    beat_frames = {round(b * fps) for b in tl["beats"]}
    cuts = [s["start_frame"] for s in tl["shots"]] + [tl["shots"][-1]["end_frame"]]
    on_beat = sum(f in beat_frames for f in cuts)
    contiguous = all(a["end_frame"] == b["start_frame"] for a, b in zip(tl["shots"], tl["shots"][1:]))
    total_ok = tl["shots"][0]["start_frame"] == 0 and tl["shots"][-1]["end_frame"] == tl["frames"] and contiguous
    return {"cuts": len(cuts), "on_beat": on_beat, "total_ok": total_ok, "ok": on_beat == len(cuts) and total_ok}
