"""`resumen doctor`: qué se comprueba y cuándo avisa."""

import pytest
from typer.testing import CliRunner

from resumen.cli import app
from resumen.core import paths
from resumen.core.config import load_config
from resumen.system import doctor, node
from resumen.system.doctor import Check


def test_a_missing_program_comes_with_its_install_order(monkeypatch):
    monkeypatch.setattr("resumen.core.tools.shutil.which", lambda name: None)
    by_name = {c.name: c for c in doctor.run_checks()}
    for name in ("ffmpeg", "ffprobe", "exiftool"):
        assert by_name[name].level == "error" and by_name[name].detail == "no está instalado" and by_name[name].fix
    assert list(by_name) == list(doctor.CHECKS), "un fallo no impide ver las demás"


def test_install_hints_for_each_system():
    assert "brew" in doctor.install_hint("ffmpeg", "darwin")
    assert "winget" in doctor.install_hint("ffmpeg", "win32")
    assert doctor.install_hint("exiftool", "linux") and doctor.install_hint("exiftool", "freebsd")
    assert doctor.install_hint("disco") == ""


def test_ffmpeg_that_cannot_render(monkeypatch):
    monkeypatch.setattr(doctor, "tool", lambda name: "/usr/bin/ffmpeg")
    monkeypatch.setattr(doctor, "ffmpeg_problems", lambda path: ["no trae drawtext"])
    c = doctor.check_ffmpeg()
    assert c.level == "error" and "no trae drawtext" in c.detail and c.fix


@pytest.mark.parametrize(
    ("version", "problem"), [("v22.12.0", None), ("v25.4.0", None), ("v18.20.1", "18.20.1"), ("", "0")]
)
def test_node_version(version, problem, monkeypatch):
    monkeypatch.setattr(node.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(node, "needed", lambda: (22,))
    monkeypatch.setattr(node, "run_tool", lambda cmd: type("R", (), {"stdout": version}))
    found = node.problem()
    assert found is None if problem is None else "hace falta la 22" in found


def test_the_version_node_needs_is_the_one_the_web_declares():
    assert node.needed() >= (20,)


def test_without_node_an_up_to_date_web_is_enough(monkeypatch):
    monkeypatch.setattr(node, "problem", lambda: "no está instalado")
    for stale, level in ((True, "error"), (False, "warning")):
        monkeypatch.setattr(doctor.web, "is_stale", lambda stale=stale: stale)
        assert doctor.check_node().level == level


def test_models_and_folders_on_a_fresh_clone(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "MODELS", tmp_path / "models")
    monkeypatch.setattr(paths, "SAMPLES", tmp_path / "samples")
    assert doctor.check_models().level == "info" and doctor.check_folders().level == "info"


def test_low_disk_space_is_a_warning(monkeypatch):
    monkeypatch.setitem(load_config()["doctor"], "min_free_gb", 10**9)
    assert doctor.check_disk().level == "warning"


@pytest.mark.parametrize(("level", "code"), [("ok", 0), ("warning", 0), ("info", 0), ("error", 1)])
def test_exit_code(level, code, monkeypatch):
    monkeypatch.setattr(doctor, "run_checks", lambda: iter([Check("ffmpeg", level, "detalle", "brew [x]")]))
    r = CliRunner().invoke(app, ["doctor"])
    assert r.exit_code == code and "detalle" in r.output and "brew [x]" in r.output
