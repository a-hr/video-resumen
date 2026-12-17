"""config.local.yaml encima de config.yaml."""

import re

import pytest

from resumen.core import config
from resumen.core.errors import UserError


@pytest.fixture
def local(tmp_path, monkeypatch):
    """Escribe un config.local.yaml y devuelve la configuración que sale."""
    monkeypatch.setattr(config, "LOCAL_CONFIG", tmp_path / "config.local.yaml")

    def load(text: str) -> dict:
        config.LOCAL_CONFIG.write_text(text, encoding="utf-8")
        return config.load_config.__wrapped__()

    return load


def shipped() -> dict:
    """config.yaml a secas, aunque este equipo tenga su config.local.yaml."""
    return config._read(config.CONFIG)


def test_only_what_is_written_changes(local):
    base, cfg = shipped(), local("render: {workers: 2}\ntools:\n")
    assert cfg["render"] == {**base["render"], "workers": 2}
    assert cfg["tools"] == base["tools"], "una sección vacía no borra la de config.yaml"


@pytest.mark.parametrize("text", ["render: {workers: 2", "hola"])
def test_a_file_that_cannot_be_used_is_explained(local, text):
    with pytest.raises(UserError, match="config.local.yaml"):
        local(text)


def test_the_example_is_valid_once_uncommented(local):
    example = (config.paths.ROOT / "config.local.example.yaml").read_text(encoding="utf-8")
    options = [line[2:] for line in example.splitlines() if re.match(r"#  *[a-z]+: ?", line)]
    assert len(options) > 8
    base, cfg = shipped(), local("\n".join(options))

    def same_keys(changed: dict, known: dict) -> None:
        assert changed.keys() == known.keys()
        for k, v in known.items():
            if isinstance(v, dict):
                same_keys(changed[k], v)

    same_keys(cfg, base)
