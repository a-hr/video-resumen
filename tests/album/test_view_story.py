"""Vista de la estructura (story.html): completa, escapada y con rutas que el navegador entiende."""

from __future__ import annotations

from html.parser import HTMLParser

import pytest

from resumen.album.view.story import build_story_view
from resumen.core.jsonio import write_json
from resumen.core.paths import folder_cache

VOID = {"meta", "img", "br", "link", "input"}


class _Tags(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.open: list[str] = []
        self.images: list[str] = []
        self.links: list[str] = []
        self.text = ""

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            self.open.append(tag)
        if tag == "img":
            self.images.append(dict(attrs)["src"])
        if tag == "a":
            self.links.append(dict(attrs)["href"])

    def handle_endtag(self, tag):
        assert self.open.pop() == tag

    def handle_data(self, data):
        self.text += data


def _asset(i: str, gps: dict | None) -> dict:
    return {
        "id": i,
        "kind": "live",
        "image": f"{i}.HEIC",
        "taken_at": "2030-05-04T10:30:00",
        "width": 4000,
        "height": 3000,
        "gps": gps,
        "thumb": f".cache/derived/{i} #1.jpg",
        "work": f".cache/derived/{i}.work.jpg",
    }


def _item(i: str, status: str, **extra) -> dict:
    item = {"id": i, "status": status, "chapter": 0, "shot": "wide", "score": {"total": 0.5}, "reasons": []}
    return item | extra


def _story() -> dict:
    scene = {
        "id": "1.1",
        "name": "Puerto <Viejo>",
        "label": "4 may",
        "kind": "excursion",
        "generic": False,
        "landmark": "Faro",
        "places": [],
        "center": {"lat": 10.0, "lon": 20.0},
        "members": ["a", "b", "c"],
        "n_candidates": 3,
        "ranked": ["b"],
        "selected": ["b"],
        "reserves": [],
        "roles": [],
    }
    chapter = {
        "name": "Villa & Mar",
        "dates": "4 may",
        "region": "Costa",
        "revisit": False,
        "show_scenes": True,
        "spreads": 2,
        "target": 3,
        "n_candidates": 3,
        "hero": "a",
        "center": {"lat": 10.1, "lon": 20.1},
        "scenes": [scene],
    }
    return {
        "name": "Viaje",
        "folder": "samples/Viaje",
        "created": "2030-06-01T12:00:00",
        "trip": {"title": "Villa & Mar", "dates": "4 may 2030", "days": 1, "countries": ["ZZ"], "km": 1.2},
        "stats": dict.fromkeys(
            ("photos", "candidates", "selected", "reserves", "chapters", "scenes", "outliers", "dup_groups"), 1
        ),
        "budget": {"pages": 24, "spreads": 13},
        "geo": {"entries": 7},
        "cover": "a",
        "closer": None,
        "outliers": [],
        "chapters": [chapter],
        "items": [
            _item("a", "cover"),
            _item("b", "selected", override="pinned"),
            _item("c", "candidate"),
            _item("d", "discarded", chapter=None, reasons=[{"code": "blurry", "label": "Borrosa <mucho>"}]),
        ],
    }


@pytest.fixture
def build(tmp_path, monkeypatch):
    monkeypatch.setattr("resumen.core.paths.ROOT", tmp_path)
    monkeypatch.setattr("resumen.core.paths.CACHE", tmp_path / ".cache")

    def make(gps: bool = True) -> tuple[_Tags, str]:
        fc = folder_cache("samples/Viaje")
        assets = [_asset(i, {"lat": 10 + k / 100, "lon": 20 + k / 50} if gps else None) for k, i in enumerate("abcd")]
        story = _story()
        if not gps:
            story["chapters"][0]["scenes"][0]["center"] = None
        write_json(fc / "assets.json", {"assets": assets})
        write_json(fc / "story.json", story)
        out = build_story_view("samples/Viaje")
        page = _Tags()
        html = out.read_text(encoding="utf-8")
        page.feed(html)
        return page, html

    return make


def test_page_is_well_formed_and_escaped(build):
    page, html = build()
    assert page.open == []
    assert "Puerto <Viejo>" in page.text and "<Viejo>" not in html
    assert "Villa & Mar" in page.text and "Borrosa <mucho> · 1" in page.text
    for label in ("Portada", "fijada", "#1", "Excursión", "1 candidatas más", "1 día"):
        assert label in page.text


def test_image_urls_are_relative_and_quoted(build):
    page, _ = build()
    assert "../derived/a%20%231.jpg" in page.images
    assert "../derived/a.work.jpg" in page.links


def test_route_needs_gps(build):
    assert "1.2 km entre escenas" in build()[0].text
    assert "Sin GPS: no hay mapa." in build(gps=False)[0].text
