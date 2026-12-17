"""Los valores por defecto del código y los de config.yaml son los mismos."""

import pytest
import yaml

from resumen.album.crop.settings import DEFAULTS as CROP
from resumen.album.maps.defaults import DEFAULTS as MAPS
from resumen.album.pagination.settings import DEFAULTS as PAGINATE
from resumen.album.texts.defaults import DEFAULTS as TEXTS
from resumen.album.texts.defaults import STYLE_DEFAULTS
from resumen.core.config import CONFIG

ALBUM = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["album"]


@pytest.mark.parametrize("section,defaults", [("crop", CROP), ("paginate", PAGINATE), ("texts", TEXTS)])
def test_config_yaml_mirrors_defaults(section, defaults):
    assert ALBUM[section] == defaults


def test_maps_mirror_defaults_except_the_city_plan():
    """Sin config, el plano de la ciudad va apagado: con él, dibujar un mapa descarga y escribe."""
    assert {k: v for k, v in ALBUM["maps"].items() if k in MAPS and k != "city"} == {
        k: v for k, v in MAPS.items() if k != "city"
    }


def test_font_sizes_mirror_defaults():
    assert ALBUM["style"]["sizes_pt"] == {k: st["size"] for k, st in STYLE_DEFAULTS.items()}
