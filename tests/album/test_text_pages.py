"""Páginas de texto: todo cabe en su caja y dentro de la zona segura, en cualquier formato."""

import json
import re

import pytest
from support.book_text import CREDITS, FLORENCIA, FORMATS, SIENA, TRIP, scene, spec_for, typesetter
from support.text_checks import check_text, inside, overlaps, page_rect

from resumen.album.layout.text_pages import (
    caption_footer,
    colophon,
    front_map_page,
    opening_text,
    scene_header,
    title_page,
)
from resumen.album.maps.route import self_crossings
from resumen.album.maps.stops import chapter_map_stops, chapter_stops, has_chapter_map, trip_stops
from resumen.album.texts.content import scene_label


@pytest.fixture(scope="module")
def ts():
    return typesetter()


@pytest.fixture(scope="module")
def spec():
    return spec_for()


def test_stops_for_maps():
    stops = trip_stops([FLORENCIA, SIENA])
    assert [s["label"] for s in stops] == ["Florencia", "Siena"] and all(s["emphasis"] for s in stops)
    # un solo destino: el mapa general enseña sus escenas
    assert [s["label"] for s in trip_stops([FLORENCIA])][:2] == ["Santa Maria Novella", "Galería Uffizi"]
    # genéricas sin rótulo; «en ruta» fuera
    ch = {**SIENA, "scenes": SIENA["scenes"] + [scene("3.4", "En ruta", 41.0, 14.0, kind="transit")]}
    assert [s["label"] for s in chapter_stops(ch)] == [None, "Piazza del Campo", None]
    # Siena: un solo lugar con nombre → sin mapa de apertura
    assert chapter_map_stops(SIENA) == [] and len(chapter_map_stops(FLORENCIA)) == 5
    assert not has_chapter_map(SIENA) and has_chapter_map(FLORENCIA)
    assert not has_chapter_map(FLORENCIA, {"min_stops": 6})


def title_areas(spec):
    g = spec.grid_rect
    return {"title": g("right", 1, 3, 10, 3), "dates": g("right", 1, 6, 10, 1), "route": g("right", 1, 7, 10, 1)}


def opening_areas(spec):
    g = spec.grid_rect
    return {
        "number": g("left", 1, 1, 9, 1),
        "title": g("left", 1, 2, 9, 2),
        "dates": g("left", 1, 4, 9, 1),
        "places": g("left", 1, 5, 9, 1),
        "map": g("left", 1, 6.5, 10, 5),
    }


@pytest.mark.parametrize("fmt", FORMATS)
def test_title_page_inside_safe_zone_and_centered(fmt):
    spec = spec_for(fmt)
    ts = typesetter(spec.scale)
    areas = title_areas(spec)
    els = title_page(ts, spec, 1, areas, TRIP)
    assert [e["id"] for e in els] == ["p001-title", "p001-dates", "p001-route"]
    col = (
        areas["title"][0],
        areas["title"][1],
        areas["title"][2],
        areas["route"][1] + areas["route"][3] - areas["title"][1],
    )
    for e in els:
        check_text(ts, spec, e, col)
        assert e["align"] == "center"
        assert e["rect"][0] >= spec.width  # página derecha: x ∈ [W, 2W]
    t, d, r = (page_rect(spec, e) for e in els)
    assert t[1] + t[3] <= d[1] + 0.01 and d[1] + d[3] <= r[1] + 0.01  # apilados en orden
    assert els[1]["text"] == "3–9 DE MAYO DE 2025"


def test_long_title_is_fitted_never_overflows(ts, spec):
    trip = {**TRIP, "title": "Vacaciones de verano por la costa de Liguria y la isla de Elba con los abuelos"}
    areas = title_areas(spec)
    els = title_page(ts, spec, 1, areas, trip)
    title = els[0]
    assert title["size_pt"] < 54 or "\n" in title["text"]
    for e in els:
        check_text(ts, spec, e)


@pytest.mark.parametrize("fmt", FORMATS)
def test_opening_text_stack_and_map(fmt):
    spec = spec_for(fmt)
    ts = typesetter(spec.scale)
    areas = opening_areas(spec)
    els = opening_text(ts, spec, 10, areas, FLORENCIA, 4, trip=TRIP)
    by = {e["id"]: e for e in els}
    assert by["p010-number"]["text"] == "IV"
    assert by["p010-title"]["text"] == "Florencia"
    assert by["p010-dates"]["text"] == "6–9 DE MAYO"  # viaje de un año: sin año
    assert by["p010-places"]["text"] == "Toscana"
    for e in els:
        if e["type"] == "text":
            check_text(ts, spec, e)
            assert e["align"] == "left" and e["rect"][0] + e["rect"][2] <= spec.width + 0.01  # página izquierda
            assert not overlaps(page_rect(spec, e), areas["map"])
    m = by["p010-map"]
    assert m["type"] == "map" and len(m["points"]) == 5 and len(m["labels"]) >= 4
    assert inside(page_rect(spec, m), spec.safe_box("left"))


def test_opening_titles_share_baseline_across_chapters(ts, spec):
    """Todas las aperturas ponen el nombre a la misma altura (con o sin acentos/descendentes)."""
    areas = opening_areas(spec)
    ys = set()
    for name in ("Roma", "Bolonia", "Ávila", "Oporto"):
        els = opening_text(ts, spec, 10, areas, {**FLORENCIA, "name": name}, 2, trip=TRIP)
        ys.add(round(next(e for e in els if e["id"] == "p010-title")["rect"][1], 3))
    assert len(ys) == 1


def test_opening_without_map_when_not_meaningful(ts, spec):
    els = opening_text(ts, spec, 8, opening_areas(spec), SIENA, 3, trip=TRIP)
    assert not [e for e in els if e["type"] == "map"]
    els = opening_text(ts, spec, 8, {k: v for k, v in opening_areas(spec).items() if k != "map"}, FLORENCIA, 4)
    assert not [e for e in els if e["type"] == "map"]
    assert next(e for e in els if e["id"] == "p008-dates")["text"] == "6–9 DE MAYO DE 2025"  # sin trip: con año


def test_opening_long_name_and_excursions(ts, spec):
    ch = {
        **FLORENCIA,
        "name": "Santiago de Compostela",
        "region": "Galicia",
        "scenes": FLORENCIA["scenes"][:2] + [scene("x", "Finisterre", 42.91, -9.26, kind="excursion")],
    }
    areas = opening_areas(spec)
    els = opening_text(ts, spec, 4, areas, ch, 12, trip=TRIP)
    by = {e["id"]: e for e in els}
    assert by["p004-number"]["text"] == "XII"
    assert by["p004-places"]["text"] == "Galicia · Finisterre"
    for e in els:
        if e["type"] == "text":
            check_text(ts, spec, e)


def test_text_stack_drops_optional_then_shrinks(ts, spec):
    """En una columna baja no cabe todo: fuera la ruta (opcional) antes que encoger."""
    g = spec.grid_rect
    areas = {"title": g("right", 1, 5, 10, 2)}
    els = title_page(ts, spec, 1, areas, TRIP)
    assert [e["id"] for e in els] == ["p001-title", "p001-dates"]  # sin la ruta…
    assert [e["size_pt"] for e in els] == [ts.size("title"), ts.size("title_dates")]  # …y sin encoger
    for e in els:
        check_text(ts, spec, e, areas["title"])
    # aún más baja: ya sin opcionales que quitar, se encoge (y sigue sin salirse)
    low = {"title": (areas["title"][0], areas["title"][1], areas["title"][2], 22.0)}
    els = title_page(ts, spec, 1, low, TRIP)
    assert [e["id"] for e in els] == ["p001-title", "p001-dates"] and els[0]["size_pt"] < ts.size("title")
    for e in els:
        check_text(ts, spec, e, low["title"])


def test_front_map_page(ts, spec):
    g = spec.grid_rect
    areas = {"map": g("left", 0, 0, 12, 10), "summary": g("left", 0, 10.5, 12, 1)}
    els = front_map_page(ts, spec, 2, areas, TRIP, trip_stops([FLORENCIA, SIENA]))
    m, s = els
    assert m["type"] == "map" and {lb["text"] for lb in m["labels"]} == {"Florencia", "Siena"}
    assert all(lb["font"] == "serif" for lb in m["labels"])  # destinos en la serif
    assert s["text"] == "7 DÍAS · 4 DESTINOS · 412 KM"
    check_text(ts, spec, s, areas["summary"])


@pytest.mark.parametrize("fmt", FORMATS)
def test_colophon(fmt):
    spec = spec_for(fmt)
    ts = typesetter(spec.scale)
    area = spec.grid_rect("left", 2, 8, 8, 4)
    els = colophon(ts, spec, spec.pages, {"colophon": area}, TRIP, {"photos": 80, "taken": 640})
    head, body = els
    assert head["text"] == "Italia 2025" and head["font"] == "serif_italic"
    assert CREDITS[0] in body["text"].split("\n")
    for e in els:
        check_text(ts, spec, e, area)
        assert e["align"] == "center"
    # pegado abajo
    assert page_rect(spec, body)[1] + page_rect(spec, body)[3] > area[1] + area[3] - 6


def test_every_text_inside_safe_zone_on_both_sides(ts, spec):
    """La misma maqueta en página izquierda y derecha: siempre dentro de la zona segura."""
    for page in (4, 5):
        side = spec.side(page)
        g = spec.grid_rect
        areas = {
            "number": g(side, 0, 0, 12, 1),
            "title": g(side, 0, 1, 12, 2),
            "dates": g(side, 0, 3, 12, 1),
            "places": g(side, 0, 4, 12, 1),
            "map": g(side, 0, 6, 12, 6),
        }
        for e in opening_text(ts, spec, page, areas, FLORENCIA, 4, trip=TRIP):
            if e["type"] == "text":
                check_text(ts, spec, e)
            else:
                assert inside(page_rect(spec, e), spec.safe_box(side))


def test_deterministic(ts, spec):
    a = opening_text(ts, spec, 10, opening_areas(spec), FLORENCIA, 4, trip=TRIP)
    b = opening_text(typesetter(), spec, 10, opening_areas(spec), FLORENCIA, 4, trip=TRIP)
    assert json.dumps(a) == json.dumps(b)


@pytest.mark.local
def test_real_trip_openings_and_captions(ts, spec, real_cache):
    story = json.loads((real_cache / "story.json").read_text(encoding="utf-8"))
    areas = opening_areas(spec)
    for i, ch in enumerate(story["chapters"]):
        for e in opening_text(ts, spec, 4 + 2 * i, areas, ch, i + 1, trip=story["trip"]):
            if e["type"] == "text":
                check_text(ts, spec, e)
            else:
                assert len(e["labels"]) >= 1
    stats = {"photos": story["stats"]["selected"], "taken": story["stats"]["photos"]}
    els = colophon(ts, spec, 42, {"colophon": spec.grid_rect("left", 2, 9, 8, 3)}, story["trip"], stats)
    assert len(els) == 2
    for e in els:
        check_text(ts, spec, e)
    # pies y cabeceras de cada escena con sus fotos elegidas (hora local de assets.json)
    assets = {a["id"]: a for a in json.loads((real_cache / "assets.json").read_text(encoding="utf-8"))["assets"]}
    items = {it["id"]: it for it in story["items"]}
    side = spec.side(7)
    cb, sb = spec.content_box(side), spec.safe_box(side)
    header = (cb[0], sb[1], cb[2], cb[1] - spec.gutter / 2 - sb[1])
    footer = (cb[0], cb[1] + cb[3] + spec.gutter / 2, cb[2], sb[1] + sb[3] - cb[1] - cb[3] - spec.gutter / 2)
    captions = 0
    for ch in story["chapters"]:
        for sc in ch["scenes"]:
            photos = [{"taken_at": assets[p]["taken_at"], "geo": items[p].get("geo")} for p in sc["selected"][:4]]
            h = scene_header(ts, spec, 7, header, scene_label(sc))
            assert (h is None) == bool(sc["generic"])
            if h:
                check_text(ts, spec, h, header)
            el = caption_footer(ts, spec, 7, footer, photos, avoid=[sc["name"], ch["name"]])
            assert el is not None  # siempre hay, al menos, la hora
            check_text(ts, spec, el, footer)
            assert el["size_pt"] == ts.size("caption")
            parts = el["text"].split(" · ")
            assert re.fullmatch(r"\d\d:\d\d(–\d\d:\d\d)?|\d+–\d+ \w+", parts[-1]), el["text"]
            assert not {p.lower() for p in parts[:-1]} & {sc["name"].lower(), ch["name"].lower()}
            captions += len(parts) > 1
    assert captions >= 5  # y casi siempre algún lugar


@pytest.mark.parametrize("area,align", [((2, 9.5, 8, 2.5), "center"), ((8, 7, 4, 3), "left")])
def test_colophon_centered_when_wide_flush_outside_when_narrow(ts, spec, area, align):
    rect = spec.grid_rect("left", *area)
    els = colophon(ts, spec, spec.pages, {"colophon": rect}, TRIP, {"photos": 80, "taken": 640})
    assert {e["align"] for e in els} == {align}  # última página: izquierda, exterior = left
    for e in els:
        check_text(ts, spec, e, rect)
    body = els[1]["text"].split("\n")
    assert "7 días · 4 destinos · 412 km" in body or align == "left"


def test_scaled_sizes_are_kept_exactly_when_they_fit(fmt="square20"):
    """En formatos escalados los cuerpos no son de décimas (46 × 2/3 = 30,67): si cabe, se
    compone a ese cuerpo, no a la décima inferior."""
    spec = spec_for(fmt)
    ts = typesetter(spec.scale)
    for style, text in (("chapter_title", "Roma"), ("chapter_dates", "7–10 de mayo"), ("title_route", "Roma")):
        assert ts.block(text, style, 150).size_pt == ts.size(style), style
    st = ts.style("chapter_title")
    assert ts.fit("Roma", st["font"], 150, ts.size("chapter_title"), 10, st["weight"]) == ts.size("chapter_title")
    els = opening_text(ts, spec, 10, opening_areas(spec), FLORENCIA, 4, trip=TRIP)
    by = {e["id"]: e for e in els}
    assert by["p010-title"]["size_pt"] == ts.size("chapter_title")
    assert by["p010-dates"]["size_pt"] == ts.size("chapter_dates")


def test_front_map_of_a_single_destination_does_not_draw_a_tangle(ts, spec):
    """Viaje de un solo destino: el mapa general son sus escenas y se trata como el de un
    capítulo (ruta solo si no se cruza). Entre destinos, la ruta va siempre."""
    areas = {"map": spec.grid_rect("left", 0, 0, 12, 10.5), "summary": spec.grid_rect("left", 0, 11, 12, 1)}
    bowtie = {
        **FLORENCIA,
        "scenes": [
            scene("a", "Uno", 43.76, 11.23),
            scene("b", "Dos", 43.78, 11.26),
            scene("c", "Tres", 43.78, 11.23),
            scene("d", "Cuatro", 43.76, 11.26),
        ],
    }
    stops = trip_stops([bowtie])
    assert not any(s["emphasis"] for s in stops)
    m = front_map_page(ts, spec, 2, areas, TRIP, stops)[0]
    assert m["type"] == "map" and m["polylines"] == [] and len(m["labels"]) == 4
    forced = front_map_page(ts, spec, 2, areas, TRIP, stops, {"chapter_route": True})[0]
    assert self_crossings(forced["polylines"]) > 0  # unida en orden se cruza
    m = front_map_page(ts, spec, 2, areas, TRIP, trip_stops([FLORENCIA, SIENA]))[0]
    assert len(m["polylines"]) == 1  # destinos: ruta siempre


def test_front_map_without_named_scenes_shows_the_destination(ts, spec):
    """Un solo destino cuyas escenas no tienen nombre (genéricas): en vez de puntos sueltos sin
    rótulo, que en papel parecen motas, el destino con su nombre en el centro."""
    areas = {"map": spec.grid_rect("left", 0, 0, 12, 10.5), "summary": spec.grid_rect("left", 0, 11, 12, 1)}
    trip = {**TRIP, "route": ["Siena"], "title": "Siena"}
    stops = trip_stops([SIENA])  # «Siena» (genérica) · Piazza del Campo · «Siena»
    assert [s["label"] for s in stops] == [None, "Piazza del Campo", None]
    m = front_map_page(ts, spec, 2, areas, trip, stops)[0]
    assert m["type"] == "map" and len(m["points"]) == 1 and m["points"][0]["emphasis"]
    assert [(lb["text"], lb["font"]) for lb in m["labels"]] == [("Siena", "serif")]
    x, y, w, h = m["rect"]
    assert abs(m["points"][0]["x"] - w / 2) < 0.01 and abs(m["points"][0]["y"] - h / 2) < 0.01
    # Con dos escenas con nombre se dibujan las escenas, como hasta ahora
    two = {**SIENA, "scenes": SIENA["scenes"] + [scene("3.4", "Fontebranda", 43.321, 11.300)]}
    m = front_map_page(ts, spec, 2, areas, trip, trip_stops([two]))[0]
    assert {lb["text"] for lb in m["labels"]} == {"Piazza del Campo", "Fontebranda"} and len(m["points"]) == 4
