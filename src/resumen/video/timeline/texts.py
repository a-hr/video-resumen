"""Título y cierre: qué dicen, cuándo salen y dónde."""

from __future__ import annotations

from dataclasses import dataclass

from resumen.photos.places import auto_title
from resumen.photos.select.scoring import visible_faces

from .text_position import text_position


@dataclass
class Texts:
    title: str | None
    subtitle: str | None
    outro: str | None
    beats: int  # lo que dura como mínimo el plano con título (o cierre)

    @property
    def first_beats(self) -> int:
        return self.beats if self.title else 0

    @property
    def last_beats(self) -> int:
        return self.beats if self.outro else 0


def resolve_texts(
    template: dict,
    assets_doc: dict,
    aliases: dict[str, str],
    title: str | None,
    subtitle: str | None,
    name: str | None,
    outro: str | None,
) -> Texts:
    """Lo que escribe el usuario manda; lo demás sale de la plantilla (lugar y fechas, con «auto»)."""
    if template.get("title") == "auto":
        place, dates = auto_title(assets_doc["assets"], assets_doc["name"], aliases, assets_doc.get("trip_name"))
        title = title if title is not None else place
        subtitle = subtitle if subtitle is not None else dates
    elif title is None and template.get("title"):
        title = template["title"].format(nombre=name or "").replace(", !", "!")
    outro = outro if outro is not None else template.get("outro")
    return Texts(title, subtitle, outro, template["title_beats"])


def _overlay(
    kind: str, text: str, subtitle: str | None, span: tuple[int, int], shot: dict, faces: list, fmt: dict, margin: float
) -> dict:
    start, end = span
    media = shot["media"]
    frame = shot["kenburns"], shot["fit"], media["width"], media["height"], fmt["width"], fmt["height"]
    return {
        "kind": kind,
        "text": text,
        "subtitle": subtitle,
        "start": round(start / fmt["fps"], 4),
        "end": round(end / fmt["fps"], 4),
        "start_frame": start,
        "end_frame": end,
        "position": text_position(faces, *frame, margin),
    }


def overlays(texts: Texts, title_end: int, shots: list[dict], feats: dict, fmt: dict, cfg: dict) -> list[dict]:
    """El título sobre el primer plano (como mucho hasta `title_end`) y el cierre sobre el último."""
    margin, min_area = cfg["render"]["blur_pad_margin"], cfg["faces"]["min_area"]

    def faces(shot: dict) -> list:
        return visible_faces(feats[shot["photo_id"]].get("faces", []), min_area)

    out = []
    if texts.title:
        first = shots[0]
        span = 0, min(first["end_frame"], title_end)
        out.append(_overlay("title", texts.title, texts.subtitle, span, first, faces(first), fmt, margin))
    if texts.outro:
        last = shots[-1]
        span = last["start_frame"], last["end_frame"]
        out.append(_overlay("outro", texts.outro, None, span, last, faces(last), fmt, margin))
    return out
