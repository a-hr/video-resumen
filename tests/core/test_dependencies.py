"""Las zonas del paquete dependen en un solo sentido (ver docs/arquitectura.md)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import resumen

SRC = Path(resumen.__file__).parent
MAY_USE = {
    "core": set(),
    "photos": {"core"},
    "video": {"core", "photos"},
    "album": {"core", "photos"},
    "system": {"core", "photos"},
    "api": {"core", "photos", "video", "album"},
    "cli": {"core", "photos", "video", "album", "system"},
}


def zones_used(file: Path) -> set[str]:
    """Zonas que importa un fichero, también dentro de las funciones y con rutas relativas."""
    package = ("resumen", *file.relative_to(SRC).parent.parts)
    used = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules = [tuple(a.name.split(".")) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            base += tuple((node.module or "").split(".")) if node.module else ()
            modules = [(*base, a.name) for a in node.names]
        else:
            continue
        used |= {m[1] for m in modules if m[0] == "resumen" and len(m) > 1}
    return used


def test_every_zone_has_its_rule():
    assert {p.name for p in SRC.iterdir() if (p / "__init__.py").exists()} == set(MAY_USE)


@pytest.mark.parametrize("zone", MAY_USE)
def test_zones_depend_one_way(zone):
    wrong = {
        str(f.relative_to(SRC)): sorted(extra)
        for f in (SRC / zone).rglob("*.py")
        if (extra := zones_used(f) - MAY_USE[zone] - {zone})
    }
    assert not wrong
