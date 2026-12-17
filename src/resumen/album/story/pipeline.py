"""Estructura completa del álbum → story.json."""

from __future__ import annotations

from pathlib import Path

from resumen.core.jsonio import write_json
from resumen.core.paths import folder_cache
from resumen.core.progress import Reporter

from .candidates import load_candidates
from .chapters import build_chapter_docs, place_undated
from .document import story_document
from .roles import Similarity, plan_book
from .trip import Trip


def run_story(folder: Path | str, rep: Reporter) -> dict:
    cand = load_candidates(folder, rep)
    with rep.stage("Capítulos y escenas"):
        trip = Trip(cand, rep.info)
    similar = Similarity(cand, trip)
    plan = plan_book(cand, trip, similar.rescaled)
    with rep.stage("Curación por escenas"):
        chapters = build_chapter_docs(cand, trip, plan, similar)
    place_undated(cand, plan, chapters)
    doc = story_document(cand, trip, plan, chapters, rep)
    write_json(folder_cache(folder) / "story.json", doc)
    return doc
