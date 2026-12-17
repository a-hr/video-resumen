"""De las fotos al vídeo: timeline, vista de depuración y render de verdad, sobre un viaje y una canción sintéticos."""

import json
import re
import subprocess

import pytest

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json, write_json
from resumen.core.progress import Reporter
from resumen.core.tools import tool
from resumen.video.music import analysis
from resumen.video.music.sources import AudioTrack
from resumen.video.render import pipeline as render
from resumen.video.render.ffmpeg import probe_output, run_ffmpeg
from resumen.video.timeline import pipeline
from resumen.video.timeline.checks import check_cuts
from resumen.video.timeline.pipeline import parse_duration, run_timeline
from resumen.video.timeline.view import build_timeline_view


@pytest.fixture
def song(workspace, monkeypatch):
    """Canción de un minuto a 120 pulsaciones, ya analizada (y con el audio vacío)."""
    path = paths.MUSIC / "pulso.wav"
    path.touch()
    track = AudioTrack(paths.rel(path), "Pulso </script>", 60.0, "local", "local:pulso.wav", "ab" * 32)
    doc = {
        "duration": 60.0,
        "tempo": 120.0,
        "beat_period": 0.5,
        "beats": [round(0.1 + 0.5 * k, 4) for k in range(119)],
        "downbeat_phase": 0,
        "intro_end": 0.0,
        "energy_hz": 10,
        "energy": [0.2 if k < 100 else 0.9 for k in range(600)],
        "wave_hz": 2,
        "wave": [[-0.5, 0.5]] * 120,
    }
    write_json(analysis.analysis_path(track.content_hash), doc)
    monkeypatch.setattr(pipeline, "resolve_track", lambda spec: track)
    return track


def make(folder, duration=10, template="vacaciones", fmt="vertical", **texts):
    return run_timeline(folder, "local:pulso.wav", duration, template, fmt, Reporter(), **texts)


@pytest.mark.parametrize("value", ["abc", -3, 0, 2, "nan", "inf"])
def test_impossible_durations(value):
    with pytest.raises(UserError, match="duración"):
        parse_duration(value, 5)


def test_durations():
    assert parse_duration("30", 5) == 30 and parse_duration("full", 5) is None


def test_unknown_template_or_format(trip, song):
    with pytest.raises(UserError, match="La plantilla «boda» no existe. Hay: vacaciones"):
        make(trip, template="boda")
    with pytest.raises(UserError, match="El formato «cuadrado»"):
        make(trip, fmt="cuadrado")


def test_timeline_is_repeatable_and_cuts_on_the_beat(trip, song):
    tl = make(trip)
    assert check_cuts(tl)["ok"] and abs(tl["duration"] - 10) <= 1
    assert tl["texts"][0]["text"] == "Lisboa" and tl["texts"][0]["subtitle"] == "10–11 de mayo de 2025"
    again = make(trip)
    assert {**again, "created": ""} == {**tl, "created": ""}


def test_check_cuts_notices_a_cut_off_the_beat(trip, song):
    tl = make(trip)
    tl["shots"][1]["start_frame"] += 4
    assert not check_cuts(tl)["ok"]


def test_birthday_texts(trip, song):
    texts = make(trip, template="felicitacion", name="Ana")["texts"]
    assert [t["text"] for t in texts] == ["¡Feliz cumpleaños, Ana!", "¡Muchas felicidades!"]
    assert make(trip, template="felicitacion")["texts"][0]["text"] == "¡Feliz cumpleaños!"


def test_without_valid_photos_it_says_what_to_do(trip, song):
    ids = [a["id"] for a in read_json(paths.CACHE / "Viaje" / "assets.json")["assets"]]
    write_json(paths.CACHE / "Viaje" / "overrides.json", dict.fromkeys(ids, "excluded"))
    with pytest.raises(UserError, match="ninguna foto válida"):
        make(trip)


def test_view_has_its_data_and_nothing_closes_the_script(trip, song):
    make(trip)
    page = build_timeline_view(trip).read_text(encoding="utf-8")
    assert page.count("</script>") == 1 and "__" not in re.sub(r"\w*__proto__", "", page)
    data = json.loads(re.search(r"^const D = (.*);$", page, re.M).group(1).replace("<\\/", "</"))
    assert data["timeline"]["audio"]["title"] == "Pulso </script>" and data["check"]["ok"]
    assert all(t.startswith("../derived/") for t in data["thumbs"].values())


def test_render_explains_what_is_missing(trip, song):
    with pytest.raises(UserError, match="aún no tiene montaje"):
        render.run_render(trip, Reporter())
    tl = make(trip)
    gone = tl["shots"][0]
    paths.absolute(gone["media"]["path"]).unlink()
    with pytest.raises(UserError, match=gone["photo_id"]):
        render.run_render(trip, Reporter())
    paths.absolute(song.path).unlink()
    with pytest.raises(UserError, match="canción"):
        render.run_render(trip, Reporter())


@pytest.mark.ffmpeg
def test_failed_ffmpeg_tells_why_even_if_it_complains_a_lot():
    cmd = [tool("ffmpeg"), "-v", "debug", "-f", "lavfi", "-i", "testsrc=d=15", "-vf", "showinfo", "-f", "null", "-"]
    run_ffmpeg(
        cmd, Reporter(), "Mucho ruido", 375
    )  # más de lo que cabe en una tubería: sin vaciarla, se quedaría parado
    with pytest.raises(RuntimeError, match="(?s)Prueba.*No such file"):
        run_ffmpeg([tool("ffmpeg"), "-v", "error", "-i", "/no/existe.mp4", "-f", "null", "-"], Reporter(), "Prueba", 1)


@pytest.mark.ffmpeg
def test_whole_video(trip, song, monkeypatch):
    """Título, fundidos, fotos con fondo desenfocado y canción, en pequeño pero de verdad."""
    small = load_config()
    small["output"]["formats"]["vertical"] = {"width": 180, "height": 320}
    small["render"]["prescale"] = 1
    monkeypatch.setattr(pipeline, "load_config", lambda: small)
    monkeypatch.setattr(render, "load_config", lambda: small)
    cmd = [tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=60", str(paths.absolute(song.path))]
    subprocess.run(cmd, check=True)

    write_json(paths.CACHE / "Viaje" / "overrides.json", {"FOTO_08": "pinned"})  # apaisada
    tl = make(trip, duration=8, template="felicitacion", name="Ana")
    assert {s["fit"] for s in tl["shots"]} == {"cover", "blur_pad"}
    segments = paths.CACHE / "Viaje" / "segments"
    segments.mkdir()
    (segments / "viejo.mkv").touch()
    out = render.run_render(trip, Reporter(), timeline=tl)
    assert out.name == "Viaje_felicitacion_vertical.mp4"
    streams = {s["codec_type"]: s for s in probe_output(out)["streams"]}
    assert (streams["video"]["width"], streams["video"]["height"]) == (180, 320) and "audio" in streams
    assert int(streams["video"]["nb_frames"]) == tl["frames"]
    assert list(paths.OUTPUT.iterdir()) == [out] and not list((paths.CACHE / "Viaje").glob("render-*"))
    assert len(list(segments.iterdir())) == len(tl["shots"])  # los de otros montajes se borran


@pytest.mark.ffmpeg
def test_a_broken_photo_stops_the_render_without_leaving_a_video(trip, song):
    tl = make(trip)
    paths.absolute(tl["shots"][0]["media"]["path"]).write_bytes(b"rota")
    with pytest.raises((RuntimeError, OSError)):
        render.run_render(trip, Reporter())
    assert not list(paths.OUTPUT.glob("*")) and not list((paths.CACHE / "Viaje" / "segments").glob("*.tmp.mkv"))
