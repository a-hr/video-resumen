"""Definiciones no válidas y el comprobador del catálogo."""

import math
from dataclasses import replace

import pytest
from support.templates import spec_of

from resumen.album.templates.checks import check_template
from resumen.album.templates.definitions import ALL, _index, catalog
from resumen.album.templates.model import SlotDef, Template
from resumen.album.templates.resolution import resolve


def test_slotdef_validation_and_duplicate_ids():
    with pytest.raises(ValueError):
        SlotDef((0, 0, 1, 1), frozenset({"left"}))
    with pytest.raises(ValueError):
        SlotDef((0, 0, 0, 1))
    with pytest.raises(ValueError):  # erratas que Literal no detecta
        SlotDef((0, 0, 1, 1), fit="contian")
    with pytest.raises(ValueError):
        SlotDef((0, 0, 1, 1), align="left")
    with pytest.raises(ValueError):
        SlotDef((0, 0, 1, 1), size="huge")
    with pytest.raises(ValueError):
        Template("x", "pages", "body", ())
    with pytest.raises(ValueError):
        Template("x", "page", "cover", ())
    t = catalog()["p1-bleed"]
    with pytest.raises(ValueError):
        _index((t, replace(t, family="otra")))


def _problems(*slots, kind="page", areas=None, header=True, footer=True):
    t = Template("bad", kind, "body", tuple(slots), dict(areas or {}), header, footer, "x")
    return " | ".join(check_template(t, spec_of()))


def test_checker_detects_design_errors():
    assert _problems(SlotDef((0, 0, 6, 6)), SlotDef((5, 0, 6, 6))).count("se solapan") == 2
    # medio módulo de hueco entre vecinos: ni medianil ni aire
    assert "ni medianil ni aire" in _problems(SlotDef((0, 0, 6, 6)), SlotDef((6.5, 0, 5.5, 6)))
    # sangrar por un borde que no toca la caja
    assert "sangra por arriba" in _problems(SlotDef((0, 2, 6, 6), frozenset({"top"})))
    assert "sangra por fuera" in _problems(SlotDef((0, 0, 6, 6), frozenset({"outer"})))
    # fuera de la retícula (más de 12 columnas) y fuera de la caja
    assert "fuera de la retícula" in _problems(SlotDef((8, 0, 6, 6)))
    assert "fuera de la caja de contenido" in _problems(SlotDef((8, 0, 6, 6)))
    # un borde a un octavo de módulo no cae en la retícula
    assert "borde exterior fuera de la retícula" in _problems(SlotDef((0, 0, 6.125, 6)))
    # área encima de una foto
    assert "toca el hueco" in _problems(SlotDef((0, 0, 6, 6)), areas={"title": (0, 5, 12, 2)})
    # pide cabecera pero la foto sangra por arriba a todo el ancho
    assert "pide cabecera" in _problems(SlotDef((0, 0, 12, 6), frozenset({"top", "inner", "outer"})))
    # en un pliego, «outer» solo vale en la columna exterior
    assert "sangra por fuera" in _problems(SlotDef((-6, 0, 12, 6), frozenset({"outer"})), kind="spread")
    assert _problems(SlotDef((0, 2, 6, 8)), SlotDef((6, 2, 6, 8))) == ""
    # un paspartú es una foto entera dentro de la caja: no puede sangrar
    assert "paspartú" in _problems(SlotDef((0, 0, 12, 12), ALL, fit="contain"), header=False, footer=False)
    # un cuarto de módulo… de 0,2: sin ancho en mm → problema, no excepción
    assert "sin tamaño" in _problems(SlotDef((0, 0, 0.2, 1)))


def test_checker_on_spreads_compares_what_each_page_shows():
    """En un pliego, el sangrado interior que pasa el lomo no se ve en la otra página: una
    página entera a sangre junto a otra maquetada (o dos a sangre que se juntan en el lomo)
    no se solapan ni están «a una medianil mal puesta»."""
    left_full = SlotDef((-12, 0, 12, 12), ALL)
    assert _problems(left_full, SlotDef((0, 2, 6, 8)), SlotDef((6, 2, 6, 8)), kind="spread", header=False) == ""
    assert _problems(left_full, SlotDef((0, 0, 12, 12), ALL), kind="spread", header=False, footer=False) == ""
    # pero en la misma página sigue valiendo la regla de la medianil
    assert "ni medianil ni aire" in _problems(SlotDef((-12, 2, 6, 8)), SlotDef((-5.5, 2, 5.5, 8)), kind="spread")
    assert "se solapan" in _problems(
        SlotDef((-12, 0, 18, 12), frozenset({"top", "bottom", "outer"})),
        SlotDef((4, 0, 8, 6)),
        kind="spread",
        header=False,
    )
    # el área de un hueco de pliego cuenta solo las páginas que ocupa
    t = Template("x", "spread", "body", (left_full,), family="x", header=False, footer=False)
    s = resolve(t, spec_of(), "spread").slots[0]
    assert s.sides == ("left",) and math.isclose(s.area, 0.5)
