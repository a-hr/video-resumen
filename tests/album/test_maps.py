import json
import math

import pytest
from support.book_text import typesetter

from resumen.album.maps.defaults import DEFAULTS
from resumen.album.maps.element import map_element, route_map
from resumen.album.maps.projection import merge_stops, project
from resumen.album.maps.route import route_under, self_crossings
from resumen.album.maps.stops import chapter_map_stops, trip_stops
from resumen.album.models import MapElement
from resumen.core.geo import haversine_km


@pytest.fixture(scope="module")
def ts():
    return typesetter()


def stop(lat, lon, label=None, emphasis=False, weight=0.0):
    return {"lat": lat, "lon": lon, "label": label, "emphasis": emphasis, "weight": weight}


# Cuatro destinos (≈300 km) y cuatro sitios de una ciudad (≈6 km)
ITALIA = [
    stop(45.44, 12.33, "Venecia", True, 40),
    stop(44.49, 11.34, "Bolonia", True, 60),
    stop(43.32, 11.33, "Siena", True, 30),
    stop(43.77, 11.25, "Florencia", True, 120),
]
OPORTO = [
    stop(41.140, -8.611, "Ribeira", weight=12),
    stop(41.141, -8.603, "Batalha", weight=14),
    stop(41.135, -8.614, "Vila Nova de Gaia", weight=8),
    stop(41.149, -8.677, "Foz do Douro", weight=5),
]
W, H = 264.0, 140.0  # el área del mapa de apertura a 30×30 (12 × 5,75 módulos)


# --- utilidades de comprobación --------------------------------------------------


def label_box(ts, lb):
    """Caja de tinta (x0, y0, x1, y1) de una etiqueta, medida con la fuente real."""
    adv = ts.measure(lb["text"], lb["font"], lb["size_pt"], lb["weight"])[0]
    x0, y0, x1, y1 = ts.ink_box(lb["text"], lb["font"], lb["size_pt"], lb["weight"])
    start = {"start": lb["x"], "middle": lb["x"] - adv / 2, "end": lb["x"] - adv}[lb["anchor"]]
    return (start + x0, lb["y"] + y0, start + x1, lb["y"] + y1)


def point_box(p):
    return (p["x"] - p["r"], p["y"] - p["r"], p["x"] + p["r"], p["y"] + p["r"])


def overlap(a, b, tol=1e-6):
    return a[0] < b[2] - tol and b[0] < a[2] - tol and a[1] < b[3] - tol and b[1] < a[3] - tol


def check_map(ts, geom, w, h, tol=0.02):
    """Invariantes: todo dentro de la caja; etiquetas sin pisarse entre sí ni pisar puntos."""
    for p in geom["points"]:
        x0, y0, x1, y1 = point_box(p)
        assert x0 >= -tol and y0 >= -tol and x1 <= w + tol and y1 <= h + tol, p
    for poly in geom["polylines"]:
        assert len(poly) >= 2
        assert all(-tol <= x <= w + tol and -tol <= y <= h + tol for x, y in poly)
    boxes = [label_box(ts, lb) for lb in geom["labels"]]
    for b, lb in zip(boxes, geom["labels"]):
        assert b[0] >= -tol and b[1] >= -tol and b[2] <= w + tol and b[3] <= h + tol, lb["text"]
        assert not any(overlap(b, point_box(p)) for p in geom["points"]), lb["text"]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            assert not overlap(boxes[i], boxes[j]), (geom["labels"][i]["text"], geom["labels"][j]["text"])


def dist(a, b):
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"])


# --- proyección y paradas --------------------------------------------------------


def test_projection_keeps_proportions_and_is_centered():
    stops = [stop(40.0, 14.0), stop(40.0, 16.0), stop(41.5, 14.0)]
    places, _ = merge_stops(stops, 0.05)
    scale = project(places, 200, 120, 10, 0.6)
    a, b, c = places
    ab = haversine_km(stops[0], stops[1])
    ac = haversine_km(stops[0], stops[2])
    assert math.hypot(b.x - a.x, b.y - a.y) / math.hypot(c.x - a.x, c.y - a.y) == pytest.approx(ab / ac, rel=0.01)
    assert b.y == pytest.approx(a.y) and c.x == pytest.approx(a.x)  # este–oeste y norte–sur, sin girar
    assert c.y < a.y  # el norte arriba
    xs, ys = [p.x for p in places], [p.y for p in places]
    assert (min(xs) + max(xs)) / 2 == pytest.approx(100) and (min(ys) + max(ys)) / 2 == pytest.approx(60)
    assert min(xs) >= 10 - 1e-9 and max(xs) <= 190 + 1e-9 and min(ys) >= 10 - 1e-9 and max(ys) <= 110 + 1e-9
    assert scale == pytest.approx(min(180 / (ab * 1.0), 100 / ac), rel=0.01)  # llena el lado que manda


def test_projection_crossing_the_antimeridian():
    places, _ = merge_stops([stop(-17.0, 179.0), stop(-17.0, 179.9), stop(-17.0, -179.9)], 0.05)
    project(places, 200, 100, 10, 0.6)
    a, b, c = places
    assert a.x < b.x < c.x  # -179,9 queda justo al este de 179,9
    assert (b.x - a.x) / (c.x - b.x) == pytest.approx(0.9 / 0.2, rel=0.01)


def test_min_span_avoids_blowing_up_tiny_trips():
    """Dos paradas a 120 m no se van a las esquinas: la escala tiene tope (`min_span_km`)."""
    places, _ = merge_stops([stop(38.7100, -9.1400), stop(38.7110, -9.1400)], 0.05)
    project(places, 200, 200, 10, 0.6)
    gap = abs(places[1].y - places[0].y)
    assert gap == pytest.approx(180 * 0.111 / 0.6, rel=0.02)


def test_merge_stops_and_visit_sequence():
    a, b = stop(40.0, 14.0, "A"), stop(40.2, 14.2, "B")
    places, seq = merge_stops([a, {**a, "label": "A2"}, a, b, a, {"lat": None, "lon": 3}], 0.05)
    assert len(places) == 2 and seq == [0, 1, 0]  # sin consecutivos repetidos
    assert places[0].labels == ["A", "A2"] and places[0].label == "A · A2"
    near = stop(40.0002, 14.0002, "A bis")  # a ~30 m: el mismo lugar
    places, seq = merge_stops([a, near], 0.05)
    assert len(places) == 1 and seq == [0]


# --- casos de mapa ---------------------------------------------------------------


def test_single_stop_is_centered_with_label_below(ts):
    g = route_map([stop(43.32, 11.33, "Siena", True)], W, H, ts)
    (p,) = g["points"]
    assert (p["x"], p["y"]) == pytest.approx((W / 2, H / 2), abs=0.01)
    (lb,) = g["labels"]
    assert lb["anchor"] == "middle" and lb["x"] == pytest.approx(W / 2, abs=0.01) and lb["y"] > p["y"]
    assert g["polylines"] == []
    check_map(ts, g, W, H)


def test_all_stops_in_the_same_place(ts):
    g = route_map([stop(41.9, 12.48, "Coliseo"), stop(41.9001, 12.4801, "Foro"), stop(41.9, 12.48)], W, H, ts)
    assert len(g["points"]) == 1 and g["polylines"] == []
    assert [lb["text"] for lb in g["labels"]] == ["Coliseo · Foro"]
    check_map(ts, g, W, H)


def test_no_stops():
    assert route_map([], W, H, None) == {"polylines": [], "points": [], "labels": []}
    assert route_map([{"lat": None, "lon": None, "label": "x"}], W, H, None)["points"] == []


def test_italia_300_km(ts):
    g = route_map(ITALIA, W, H, ts)
    check_map(ts, g, W, H)
    assert len(g["points"]) == 4 and len(g["polylines"]) == 3
    assert {lb["text"] for lb in g["labels"]} == {"Venecia", "Bolonia", "Siena", "Florencia"}
    assert all(lb["font"] == "serif" and lb["weight"] == 500 for lb in g["labels"])  # destinos en la serif
    r = DEFAULTS["emphasis_r_mm"]
    assert all(p["r"] == pytest.approx(r) and p["emphasis"] for p in g["points"])
    # la ruta no toca los puntos: se corta a line_gap del borde
    gap = DEFAULTS["line_gap_mm"]
    for poly, (a, b) in zip(g["polylines"], zip(g["points"], g["points"][1:])):
        (x0, y0), (x1, y1) = poly[0], poly[-1]
        assert math.hypot(x0 - a["x"], y0 - a["y"]) == pytest.approx(a["r"] + gap, abs=0.02)
        assert math.hypot(x1 - b["x"], y1 - b["y"]) == pytest.approx(b["r"] + gap, abs=0.02)
        mid = poly[len(poly) // 2]  # combada, no recta
        chord = ((b["x"] - a["x"]), (b["y"] - a["y"]))
        off = abs((mid[0] - a["x"]) * chord[1] - (mid[1] - a["y"]) * chord[0]) / math.hypot(*chord)
        assert off > 0.05 * math.hypot(*chord)


def test_oporto_6_km(ts):
    g = route_map(OPORTO, W, H, ts)
    check_map(ts, g, W, H)
    assert len(g["points"]) == 4 and len(g["labels"]) == 4
    assert all(lb["font"] == "sans" and lb["size_pt"] == 8 for lb in g["labels"])
    pts = g["points"]
    # Foz do Douro (6 km al oeste) a la izquierda; el dibujo llena el ancho dentro del margen
    assert pts[3]["x"] < min(p["x"] for p in pts[:3])
    margin = DEFAULTS["margin_mm"] + DEFAULTS["margin_frac"] * H
    assert max(p["x"] for p in pts) - min(p["x"] for p in pts) == pytest.approx(W - 2 * margin, rel=0.01)


def test_many_stops_never_overlap(ts):
    """15 escenas apiñadas en 2 km: puntos todos; etiquetas, las que quepan, sin pisarse."""
    stops = [
        stop(
            41.89 + 0.012 * math.sin(i * 2.4) * (i / 15),
            12.48 + 0.016 * math.cos(i * 2.4) * (i / 15),
            f"Escena número {i}",
            weight=30 - i,
        )
        for i in range(15)
    ]
    for w, h, style in ((W, H, "map_label_small"), (120, 80, "map_label_small"), (60, 40, "map_label")):
        g = route_map(stops, w, h, ts, label_style=style)
        check_map(ts, g, w, h)
        assert len(g["points"]) == 15
        assert len(g["labels"]) >= (10 if w == W else 1)
    # si faltan etiquetas, faltan las de menos peso
    g = route_map(stops, 60, 40, ts)
    shown = {lb["text"] for lb in g["labels"]}
    assert "Escena número 0" in shown or len(shown) == 0


def test_tiny_box_does_not_crash_and_prioritizes_emphasis(ts):
    stops = [stop(40.0, 14.0, "Un nombre larguísimo de escena"), stop(40.01, 14.01, "Roma", True)]
    g = route_map(stops, 30, 12, ts)
    check_map(ts, g, 30, 12)
    assert len(g["points"]) == 2
    assert [lb["text"] for lb in g["labels"]] == ["Roma"]


def test_box_smaller_than_a_point_gives_no_map(ts):
    assert route_map(ITALIA, 2.0, 2.0, ts) == {"polylines": [], "points": [], "labels": []}
    g = route_map(ITALIA, 6.0, 3.0, ts)  # cabe el dibujo, quizá sin nombres
    assert len(g["points"]) == 4
    check_map(ts, g, 6.0, 3.0)


def test_unlabeled_stops_are_minor_points(ts):
    g = route_map(
        [stop(43.33, 11.34), stop(43.315, 11.313, "Fontebranda"), stop(43.317, 11.332, "Piazza del Campo")], W, H, ts
    )
    radii = [p["r"] for p in g["points"]]
    assert radii == [DEFAULTS["minor_r_mm"], DEFAULTS["point_r_mm"], DEFAULTS["point_r_mm"]]
    assert len(g["labels"]) == 2


def test_label_avoids_covering_the_route(ts):
    """Dos paradas en horizontal: la de la izquierda no pone su nombre encima de la ruta."""
    g = route_map([stop(40.0, 14.0, "Oeste"), stop(40.0, 14.5, "Este")], W, H, ts)
    by = {lb["text"]: lb for lb in g["labels"]}
    assert by["Oeste"]["anchor"] == "end" and by["Este"]["anchor"] == "start"
    for lb in g["labels"]:
        assert route_under(label_box(ts, lb), g["polylines"]) == 0


def test_label_keeps_clear_of_neighbour_points(ts):
    """Un nombre no se acerca a otro punto si tiene sitio: no debe parecer que lo rotula."""
    g = route_map(
        [
            stop(43.7650, 11.2500, "Palacio Pitti", weight=12),
            stop(43.7642, 11.2555, "Ponte Vecchio", weight=25),
            stop(43.7838, 11.2453, "San Lorenzo", weight=18),
            stop(43.7789, 11.2176, "Parque de Cascine"),
        ],
        W,
        H,
        ts,
        route=False,
    )
    clear = DEFAULTS["label_clear_mm"]
    for lb in g["labels"]:
        b = label_box(ts, lb)
        roomy = (b[0] - clear, b[1] - clear, b[2] + clear, b[3] + clear)
        near = [p for p in g["points"] if overlap(roomy, point_box(p))]
        assert len(near) == 1, lb["text"]  # solo su propio punto


def box_offset(p, b):
    """(dx, dy) del centro del punto a la caja de tinta (0 si la caja lo abarca en ese eje)."""
    return max(b[0] - p["x"], 0.0, p["x"] - b[2]), max(b[1] - p["y"], 0.0, p["y"] - b[3])


def check_labels_hug_their_points(ts, g, names):
    """Cada etiqueta, junto a SU punto (no a otro): a `r + gap` en horizontal o vertical (con
    las mayúsculas centradas en el punto si va a un lado) o en diagonal a 45°. Devuelve el nº
    de diagonales."""
    gap, diag = DEFAULTS["label_gap_mm"], 0
    for lb in g["labels"]:
        p = g["points"][names.index(lb["text"])]
        d = p["r"] + gap
        b = label_box(ts, lb)
        dx, dy = box_offset(p, b)
        if dx > 1e-6 and dy > 1e-6:  # diagonal: esquina a 0,72·d en x e y
            diag += 1
            assert dx == pytest.approx(0.72 * d, abs=0.02) and dy == pytest.approx(0.72 * d, abs=0.02), lb
        else:
            assert max(dx, dy) == pytest.approx(d, abs=0.02), lb
            if dy <= 1e-6 and lb["anchor"] != "middle":  # a un lado: mayúsculas centradas
                cap = ts.metrics(lb["font"], lb["size_pt"], lb["weight"])[2]
                assert lb["y"] - cap / 2 == pytest.approx(p["y"], abs=0.02), lb
    return diag


def test_label_geometry_uses_real_font_metrics(ts):
    g = route_map(ITALIA, W, H, ts)
    check_labels_hug_their_points(ts, g, [s["label"] for s in ITALIA])


# Doce destinos (Portugal y Andalucía): los nombres compiten por el sitio.
ROUTE_12 = [
    stop(la, lo, n, True, 10)
    for n, la, lo in (
        ("Lisboa", 38.72, -9.14),
        ("Sintra", 38.80, -9.38),
        ("Cascais", 38.70, -9.42),
        ("Évora", 38.57, -7.91),
        ("Lagos", 37.10, -8.67),
        ("Faro", 37.02, -7.93),
        ("Sevilla", 37.39, -5.98),
        ("Córdoba", 37.88, -4.78),
        ("Granada", 37.18, -3.60),
        ("Málaga", 36.72, -4.42),
        ("Ronda", 36.74, -5.17),
        ("Cádiz", 36.53, -6.29),
    )
]


@pytest.mark.parametrize("w,h", [(264, 252), (176, 168), (120, 100)])
def test_destinations_can_use_diagonal_positions(ts, w, h):
    """Los destinos (punto grande) también pueden rotularse en diagonal: su propio punto no
    veta la posición (la caja holgada tocaba el cuadrado del punto y solo quedaban 4 de 8)."""
    g = route_map(ROUTE_12, w, h, ts)
    check_map(ts, g, w, h)
    assert len(g["labels"]) == len(ROUTE_12)
    assert check_labels_hug_their_points(ts, g, [s["label"] for s in ROUTE_12]) > 0


def test_non_finite_coordinates_are_ignored(ts):
    g = route_map([stop(float("nan"), 14.2, "Nada"), stop(40.0, 14.0, "A"), stop(40.2, 14.3, "B")], W, H, ts)
    assert len(g["points"]) == 2 and {lb["text"] for lb in g["labels"]} == {"A", "B"}
    assert all(math.isfinite(v) for p in g["points"] for v in (p["x"], p["y"]))


# --- ruta: cruces ----------------------------------------------------------------


def test_route_under_and_self_crossings():
    assert route_under((2, 4, 6, 6), [[(0, 5), (10, 5)]]) == pytest.approx(4.0)
    assert route_under((2, 4, 6, 6), [[(0, 0), (10, 0)]]) == 0
    assert route_under((2, 4, 6, 6), [[(4, 0), (4, 10)]]) == pytest.approx(2.0)
    assert self_crossings([[(0, 0), (10, 10)], [(0, 10), (10, 0)]]) == 1
    assert self_crossings([[(0, 0), (10, 0)], [(0, 1), (10, 1)]]) == 0
    assert self_crossings([[(0, 0), (5, 0)], [(5, 0), (5, 5)]]) == 0  # tocarse en un extremo no es cruzarse
    comb = [[(0, 0), (10, 10)], [(0, 10), (10, 0)], [(0, 5), (10, 5)]]  # tres cruces
    assert self_crossings(comb) == 3 and self_crossings(comb, limit=1) == 1


def test_auto_route_drops_tangled_paths(ts):
    # recorrido en «pajarita»: A → B → C → D se cruza consigo mismo
    bowtie = [stop(40.00, 14.00, "A"), stop(40.02, 14.03, "B"), stop(40.02, 14.00, "C"), stop(40.00, 14.03, "D")]
    full = route_map(bowtie, W, H, ts, route=True)
    assert len(full["polylines"]) == 3 and self_crossings(full["polylines"]) > 0
    assert route_map(bowtie, W, H, ts, route="auto")["polylines"] == []
    # sin cruces, «auto» dibuja la ruta igual que True; y False nunca
    assert route_map(ITALIA, W, H, ts, route="auto") == route_map(ITALIA, W, H, ts, route=True)
    assert route_map(ITALIA, W, H, ts, route=False)["polylines"] == []


def test_there_and_back_does_not_overlap(ts):
    """Ida y vuelta (A → B → A): los dos tramos se comban a lados opuestos, sin cruzarse."""
    g = route_map([stop(40.0, 14.0, "A"), stop(40.0, 14.4, "B"), stop(40.0, 14.0, "A")], W, H, ts, route="auto")
    assert len(g["polylines"]) == 2 and self_crossings(g["polylines"]) == 0
    mids = [poly[len(poly) // 2][1] for poly in g["polylines"]]
    assert (mids[0] - g["points"][0]["y"]) * (mids[1] - g["points"][0]["y"]) < 0


# --- elemento y formato ------------------------------------------------------------


def test_map_element_validates_and_scales_with_format():
    small = typesetter(200 / 300)
    rect = (312.0, 140.0, 176.0, 93.0)
    el = map_element(small, "p005-map", [5], rect, ITALIA)
    MapElement(**el)
    assert el["rect"] == rect and el["stroke"] == "#8a847a" and el["fill"] == "#23211e"
    assert el["stroke_mm"] == pytest.approx(DEFAULTS["stroke_mm"] * 2 / 3, abs=1e-3)
    assert el["dash_mm"] == pytest.approx([1.2 * 2 / 3, 1.0 * 2 / 3], abs=1e-3)
    assert all(p["r"] == pytest.approx(DEFAULTS["emphasis_r_mm"] * 2 / 3, abs=1e-3) for p in el["points"])
    check_map(small, el, rect[2], rect[3])
    assert all(lb["size_pt"] == small.size("map_destination") for lb in el["labels"])
    nodash = map_element(small, "m", [5], rect, ITALIA, {"dash_mm": None})
    assert nodash["dash_mm"] is None


def test_deterministic(ts):
    a = route_map(OPORTO + ITALIA, W, H, ts)
    b = route_map(OPORTO + ITALIA, W, H, typesetter())
    assert json.dumps(a) == json.dumps(b)


@pytest.mark.local
def test_real_trip_maps(ts, real_cache):
    story = json.loads((real_cache / "story.json").read_text(encoding="utf-8"))
    g = route_map(trip_stops(story["chapters"]), 264, 228, ts)
    check_map(ts, g, 264, 228)
    assert len(g["labels"]) == len(story["chapters"])
    for ch in story["chapters"]:
        stops = chapter_map_stops(ch)
        if not stops:
            continue
        g = route_map(stops, W, H, ts, label_style="map_label", route=DEFAULTS["chapter_route"])
        check_map(ts, g, W, H)
        named = {s["label"] for s in stops if s["label"]}
        assert {lb["text"] for lb in g["labels"]} == named  # caben todos los nombres
        assert self_crossings(g["polylines"]) == 0
