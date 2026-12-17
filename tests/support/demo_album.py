"""Un álbum pequeño con todo tipo de pliegos, para probar las vistas y las comprobaciones."""

from pathlib import Path

from resumen.album.models import (
    Album,
    FontRef,
    Format,
    ImageRef,
    MapElement,
    MapLabel,
    MapPoint,
    Margins,
    PhotoElement,
    Spread,
    Style,
    TextElement,
)

W, H, B = 300.0, 300.0, 3.0


FORMAT = Format(
    name="square30",
    width_mm=W,
    height_mm=H,
    bleed_mm=B,
    safe_mm=12,
    fold_mm=10,
    dpi_target=300,
    dpi_min=200,
    gutter_mm=5,
    margins=Margins(top=18, bottom=24, outer=18, inner=22),
    columns=12,
    rows=12,
)


FONTS = [
    FontRef(key="serif", family="Cormorant Garamond", path="assets/fonts/CormorantGaramond[wght].ttf", variable=True),
    FontRef(key="sans", family="Montserrat", path="assets/fonts/Montserrat-Medium.ttf"),
]


STYLE = Style(paper="#ffffff", ink="#23211e", muted="#8a847a", fonts=FONTS)


def image(derived: Path, key: str, w: int = 4000, h: int = 3000) -> ImageRef:
    return ImageRef(
        original=f"samples/X/{key}.HEIC",
        work=str(derived / f"{key}_w.jpg"),
        thumb=str(derived / f"{key}_t.jpg"),
        width=w,
        height=h,
    )


def photo(derived, pid, rect, pages, crop, *, key=None, dpi=320.0, **kw) -> PhotoElement:
    return PhotoElement(
        id=f"e-{pid}",
        pages=pages,
        rect=rect,
        photo_id=pid,
        image=image(derived, key or pid.lower()),
        crop=crop,
        dpi=dpi,
        kept=crop[2] * crop[3],
        **kw,
    )


def text(eid, page, rect, txt, style="caption", font="sans", size=7.0, **kw) -> TextElement:
    return TextElement(
        id=eid, pages=[page], rect=rect, text=txt, style=style, font=font, size_pt=size, color="#8a847a", **kw
    )


# Panorámica a doble página (606 × 180 mm) con su recorte exacto sobre una foto 4:3
PANO_RECT = (-B, 60.0, 2 * W + 2 * B, 180.0)


_ch = (4000 / 3000) / (PANO_RECT[2] / PANO_RECT[3])


PANO_CROP = (0.0, (1 - _ch) / 2, 1.0, _ch)


def make_album(derived, **over) -> Album:
    """Libro de 6 páginas: título | inicio (mapa + portada a sangre) | cuerpo | cierre."""
    spreads = [
        Spread(
            index=1,
            kind="title",
            pages=(None, 1),
            templates=[None, "title"],
            elements=[
                text(
                    "t-title",
                    1,
                    (330, 120, 240, 30),
                    "Viaje",
                    style="title",
                    font="serif",
                    size=54,
                    weight=500,
                    align="center",
                    valign="bottom",
                ),
            ],
        ),
        Spread(
            index=2,
            kind="front",
            pages=(2, 3),
            templates=["front_map", "front_photo"],
            cost=0.4,
            cost_detail={"recorte": 0.3, "ppp": 0.1},
            elements=[
                MapElement(
                    id="m-front",
                    pages=[2],
                    rect=(30, 40, 240, 200),
                    polylines=[[(10, 20), (50.5, 60), (200, 150)]],
                    points=[MapPoint(x=10, y=20, r=1.2, emphasis=True), MapPoint(x=200, y=150, r=0.8)],
                    labels=[MapLabel(x=197, y=151, text="Roma <norte>", anchor="end", size_pt=8)],
                    stroke="#8a847a",
                    fill="#23211e",
                ),
                photo(
                    derived,
                    "A",
                    (W - B, -B, W + 2 * B, H + 2 * B),
                    [3],
                    (0.125, 0, 0.75, 1),
                    role="cover",
                    size="hero",
                    bleed=["top", "bottom", "outer", "inner"],
                ),
            ],
        ),
        Spread(
            index=3,
            kind="body",
            pages=(4, 5),
            chapter="c1",
            scenes=["1.1", "1.2"],
            templates=["p1-a", "p1-b"],
            cost=1.25,
            cost_detail={"recorte": 0.8, "ritmo": 0.45, "color": 0.0},
            elements=[
                photo(derived, "B", (22, 18, 200, 180), [4], (0.1, 0.2, 0.5, 0.6), scene="1.1"),
                photo(
                    derived,
                    "C",
                    (322, 18, 200, 150),
                    [5],
                    (0, 0, 1, 1),
                    scene="1.2",
                    dpi=150.0,
                    warnings=["cara en el pliegue"],
                ),
                photo(derived, "D", (322, 180, 120, 90), [5], (0, 0, 1, 1), scene="1.2", dpi=250.0),
                text("t-scene", 4, (30, 12, 120, 4), "ISOLA DELLA GIUDECCA", style="scene", tracking=0.2),
                text("t-cap", 5, (420, 280, 160, 5), "Galleria · 17:40–18:05", tracking=0.04, align="right"),
            ],
        ),
        Spread(
            index=4,
            kind="closing",
            pages=(6, None),
            templates=["closing", None],
            elements=[
                photo(derived, "E", (60, 40, 180, 135), [6], (0, 0, 1, 1), fit="contain", role="closer"),
                text(
                    "t-col",
                    6,
                    (40, 200, 220, 40),
                    "7 días · 4 destinos\nMapas: GeoNames (CC BY 4.0)",
                    style="colophon",
                    font="serif",
                    size=10,
                    weight=400,
                    align="center",
                    line_height=1.5,
                ),
            ],
        ),
    ]
    doc = {
        "folder": "samples/Viaje",
        "name": "Viaje",
        "created": "2025-06-01T10:00:00+02:00",
        "format": FORMAT,
        "pages": 6,
        "style": STYLE,
        "title": "Viaje",
        "dates": "3–9 de mayo de 2025",
        "spreads": spreads,
        "stats": {"photos": 5, "kept_mean": 0.8},
        "warnings": ["Aviso de prueba"],
        "timings": {"paginación": 0.42},
    }
    doc.update(over)
    return Album(**doc)
