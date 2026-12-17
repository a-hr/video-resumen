"""Vista HTML de depuración: forma de onda, beats, energía y planos."""

from __future__ import annotations

import html
import json
from pathlib import Path

from resumen.core.files import atomic_path
from resumen.core.html import read_asset, rel_url
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache
from resumen.core.trips import name_of
from resumen.video.music.analysis import load_analysis

from .checks import check_cuts

SONG_FIELDS = ("duration", "energy_hz", "energy", "wave_hz", "wave", "intro_end")


def timeline_page(name: str, data: dict) -> str:
    parts = {
        "__CSS__": read_asset(__package__, "timeline.css"),
        "__JS__": read_asset(__package__, "timeline.js"),
        "__NAME__": html.escape(name),
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),  # que no cierre el <script>
    }
    page = read_asset(__package__, "timeline.html")
    for mark, value in parts.items():
        page = page.replace(mark, value)
    return page


def build_timeline_view(folder: Path | str) -> Path:
    fc = folder_cache(folder)
    tl = read_json(fc / "timeline.json")
    song = load_analysis(tl["audio"]["content_hash"])
    thumbs = {a["id"]: a["thumb"] for a in read_json(fc / "assets.json")["assets"]}
    data = {
        "timeline": tl,
        "song": {k: song[k] for k in SONG_FIELDS},
        "thumbs": {s["photo_id"]: rel_url(thumbs[s["photo_id"]], fc) for s in tl["shots"]},
        "check": check_cuts(tl),
    }
    out = fc / "timeline.html"
    with atomic_path(out) as tmp:
        tmp.write_text(timeline_page(name_of(folder), data), encoding="utf-8")
    return out
