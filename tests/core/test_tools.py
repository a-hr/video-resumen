import sys
from types import SimpleNamespace

import pytest

from resumen.core import tools
from resumen.core.errors import UserError


def fake_ffmpeg(version, filters, encoders="libx264 aac"):
    out = {"-version": version, "-filters": filters, "-encoders": encoders}
    return lambda cmd, **kw: SimpleNamespace(stdout=out[cmd[-1]], stderr="", returncode=0)


def test_an_old_or_incomplete_ffmpeg_is_explained(monkeypatch):
    monkeypatch.setattr(tools, "run_tool", fake_ffmpeg("ffmpeg version 6.1.1-3ubuntu5 Copyright", "xfade zoompan"))
    problems = tools.ffmpeg_problems("ffmpeg-viejo")
    assert "versión 6" in problems[0] and problems[1] == "no trae drawtext, zscale"
    monkeypatch.setattr(tools, "tool", lambda name: "ffmpeg-viejo")
    with pytest.raises(UserError, match="no sirve para hacer el vídeo"):
        tools.require_ffmpeg()


def test_development_builds_are_judged_by_what_they_have(monkeypatch):
    everything = "drawtext zscale zoompan xfade"
    for version in ("ffmpeg version n7.1.2 Copyright", "ffmpeg version N-119584-g1a2b3c Copyright"):
        monkeypatch.setattr(tools, "run_tool", fake_ffmpeg(version, everything))
        assert tools.ffmpeg_problems("ffmpeg") == []


def test_tool_output_is_always_utf8():
    res = tools.run_tool([sys.executable, "-c", "import sys; sys.stdout.buffer.write('Señal'.encode())"])
    assert res.stdout == "Señal"
