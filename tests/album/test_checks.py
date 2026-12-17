"""Comprobaciones de diseño de la maqueta."""

from support.demo_album import PANO_CROP, PANO_RECT, B, H, W, photo, text

from resumen.album.checks import check_album, check_spread, spec_of
from resumen.album.models import (
    ImageRef,
    MapElement,
    PhotoElement,
    Spread,
)


def test_check_spread_accepts_a_clean_spread(album):
    spec = spec_of(album)
    for sp in album.spreads:
        assert check_spread(sp, spec) == [], sp.index
    pano = Spread(
        index=9,
        kind="body",
        pages=(4, 5),
        templates=["pano"],
        elements=[
            PhotoElement(
                id="p",
                pages=[4, 5],
                rect=(-B, -B, 2 * W + 2 * B, H + 2 * B),
                photo_id="P",
                image=ImageRef(original="o", work="w", thumb="t", width=6060, height=3060),
                crop=(0, 0, 1, 1),
                dpi=250,
                kept=1,
            )
        ],
    )
    assert check_spread(pano, spec) == []


def test_check_spread_flags_geometry_problems(derived, album):
    spec = spec_of(album)
    sp = Spread(
        index=9,
        kind="body",
        pages=(4, 5),
        templates=["x", "y"],
        elements=[
            text("edge", 4, (5, 5, 100, 10), "cerca del corte"),
            text("fold", 4, (200, 100, 95, 10), "en el pliegue"),
            photo(derived, "SQ", (22, 18, 200, 200), [4], (0, 0, 1, 1), key="b"),  # 4:3 en un hueco 1:1
            photo(derived, "OUT", (-10, 0, 100, 75), [4], (0, 0, 1, 1), key="c"),
            MapElement(id="m", pages=[5], rect=(290, 50, 100, 100), stroke="#000", fill="#000"),
        ],
    )
    msgs = check_spread(sp, spec)
    assert "mapa m: ocupa págs. 4–5 pero dice pág. 5" in msgs  # cruza el lomo
    assert "texto «cerca del corte»: fuera de la zona segura" in msgs
    assert "texto «en el pliegue»: fuera de la zona segura" in msgs
    assert "SQ: recorte deformado (aspecto 1,33 en un hueco de 1,00)" in msgs
    assert "OUT: se sale del sangrado" in msgs
    assert "mapa m: fuera de la zona segura" in msgs
    assert len(msgs) == 6


def test_check_spread_pages_must_match_geometry(derived, album):
    spec = spec_of(album)
    ok = photo(derived, "R", (W - B, -B, W + 2 * B, H + 2 * B), [5], (0.125, 0, 0.75, 1), key="a")  # sangre interior
    wrong = photo(derived, "L", (22, 18, 200, 150), [5], (0, 0, 1, 1), key="b")
    pano = photo(derived, "P", PANO_RECT, [4], PANO_CROP, key="c")
    sp = Spread(index=9, kind="body", pages=(4, 5), templates=["x", "y"], elements=[ok, wrong, pano])
    assert check_spread(sp, spec) == ["L: ocupa pág. 4 pero dice pág. 5", "P: ocupa págs. 4–5 pero dice pág. 4"]
    lonely = Spread(
        index=1,
        kind="title",
        pages=(None, 1),
        templates=[None, "t"],
        elements=[text("ghost", 1, (30, 100, 100, 10), "en la nada")],
    )
    assert check_spread(lonely, spec) == ["texto «en la nada»: cae en una página que no existe en este pliego"]


def test_check_album_pages_and_repeated_photos(derived, album):
    spec = spec_of(album)
    assert check_album(album, spec) == []
    album.spreads[3].elements[0] = photo(derived, "B", (60, 40, 180, 135), [6], (0, 0, 1, 1))
    assert check_album(album, spec) == ["B aparece 2 veces (pliegos 3, 4)"]
    album.spreads.pop(2)
    assert any("no cubren las 6 páginas" in m for m in check_album(album, spec))
