"""Estilos del álbum: retoques de config.yaml sobre la base común."""

import pytest

from resumen.album.geometry.spec import spec_from_config
from resumen.album.styles import ALLOWED, labels, merge, style_name, styled
from resumen.album.texts.typesetter import Typesetter
from resumen.core.config import load_config

ACFG = load_config()["album"]


def test_merge_goes_section_by_section_and_touches_nothing():
    base = {"a": {"x": 1, "y": {"z": 2}}, "b": [1, 2]}
    assert merge(base, {"a": {"y": {"w": 3}}, "b": [9]}) == {"a": {"x": 1, "y": {"z": 2, "w": 3}}, "b": [9]}
    assert base == {"a": {"x": 1, "y": {"z": 2}}, "b": [1, 2]}


def test_classic_is_the_base_and_unknown_falls_back():
    assert styled(ACFG, "clasico") == ACFG
    assert style_name(ACFG, None) == style_name(ACFG, "borrado") == ACFG["default_style"]


@pytest.mark.parametrize("name", list(ACFG["styles"]))
def test_every_style_is_usable(name):
    extra = set(ACFG["styles"][name]) - {"label", "hint"}
    assert extra <= set(ALLOWED), f"secciones que un estilo no puede tocar: {extra - set(ALLOWED)}"
    cfg = styled(ACFG, name)
    spec = spec_from_config(cfg, 24)
    assert min(spec.safe_box("left")[2:]) > 200
    ts = Typesetter(cfg["style"], 1.0, cfg.get("texts"))
    for key in ("title", "chapter_title", "scene", "caption", "map_label"):
        assert ts.measure("Venecia", ts.style(key)["font"], ts.size(key), ts.style(key)["weight"])[0] > 0
    assert ts.style_doc(name)["name"] == name


def test_labels_for_the_web():
    assert [s["id"] for s in labels(ACFG)] == list(ACFG["styles"]) and all(s["label"] for s in labels(ACFG))
