"""Render: aritmética de fundidos, grafo de montaje, color, textos y renders reales en miniatura."""

import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageFont

from resumen.core import paths
from resumen.core.color import color_filter
from resumen.core.config import load_config
from resumen.core.tools import tool
from resumen.video.render.assets import rounded_mask, scrim
from resumen.video.render.graph import assemble_graph, half_fades
from resumen.video.render.segments import fit_size, render_segment, segment_spec, spec_hash
from resumen.video.render.text import filter_path, fit_font_size, split_two_lines, text_layers

FMT = {"name": "vertical", "width": 180, "height": 320, "fps": 30}
RC = {"prescale": 1, "blur_pad_margin": 0.94, "intermediate_crf": 18}
FONT = paths.ROOT / "assets/fonts/Montserrat-Bold.ttf"


def shot(i, a, b, path, fit="cover", fade=0.0, w=300, h=400):
    kb = (
        {"start": [0.1, 0.0, 0.75, 1.0], "end": [0.15, 0.05, 0.69, 0.92], "easing": "ease_in_out"}
        if fit == "cover"
        else {"start": [0, 0, 1, 1], "end": [0.02, 0.02, 0.96, 0.96], "easing": "ease_in_out"}
    )
    return {
        "index": i,
        "start_frame": a,
        "end_frame": b,
        "fit": fit,
        "kenburns": kb,
        "media": {"type": "image", "path": str(path), "width": w, "height": h},
        "transition_in": {"type": "crossfade" if fade else "cut", "duration": fade},
    }


def timeline(shots, frames):
    return {"format": FMT, "shots": shots, "frames": frames, "fade_in": 0.2, "fade_out": 0.3}


def test_half_fades_are_centered_on_the_cut():
    tl = timeline([shot(0, 0, 30, "x"), shot(1, 30, 60, "x", fade=0.4), shot(2, 60, 90, "x")], 90)
    # 0,4 s a 30 fps = 12 fotogramas → 6 antes y 6 después del corte
    assert half_fades(tl) == [(0, 6), (6, 0), (0, 0)]


def test_assembled_length_equals_timeline_frames():
    shots = [shot(0, 0, 30, "x"), shot(1, 30, 75, "x", fade=0.4), shot(2, 75, 100, "x")]
    tl = timeline(shots, 100)
    seg = [pre + (s["end_frame"] - s["start_frame"]) + post for s, (pre, post) in zip(shots, half_fades(tl))]
    graph, length = assemble_graph(tl, seg, [])
    assert length == 100
    assert "xfade" in graph and "concat" in graph


def test_segment_hash_changes_only_with_what_matters():
    s = shot(0, 0, 30, "a.jpg")
    h1 = spec_hash(segment_spec(s, FMT, 0, 0, RC))
    assert h1 == spec_hash(segment_spec({**s, "index": 7, "start_frame": 100, "end_frame": 130}, FMT, 0, 0, RC))
    assert h1 != spec_hash(segment_spec(s, FMT, 0, 6, RC))


def test_color_filter_tonemaps_hdr_and_converts_p3():
    hdr = color_filter({"range": "tv", "primaries": "bt2020", "transfer": "arib-std-b67", "hdr": "dolby_vision"})
    assert "tonemap" in hdr and "tin=arib-std-b67" in hdr
    sdr = color_filter({"range": "pc", "primaries": "smpte432", "transfer": "bt709", "matrix": "smpte170m"})
    assert "pin=smpte432" in sdr and "rin=full" in sdr and "min=170m" in sdr and "tonemap" not in sdr


def test_fit_size_is_even_and_inside_frame():
    w, h = fit_size(4032, 3024, 1080, 1920, 0.94)
    assert w % 2 == 0 and h % 2 == 0 and w <= 1080 and h <= 1920


@pytest.mark.ffmpeg
def test_tiny_real_render(tmp_path, workspace):
    """Dos planos (uno con fondo desenfocado) y un fundido, renderizados de verdad."""
    img = tmp_path / "foto.jpg"
    Image.new("RGB", (300, 400), (40, 120, 200)).save(img)
    wide = tmp_path / "ancha.jpg"
    Image.new("RGB", (400, 300), (200, 120, 40)).save(wide)
    shots = [shot(0, 0, 20, img), shot(1, 20, 40, wide, fit="blur_pad", fade=0.2, w=400, h=300)]
    tl = timeline(shots, 40)
    paths, seg = [], []
    for s, (pre, post) in zip(shots, half_fades(tl)):
        spec = segment_spec(s, FMT, pre, post, RC)
        paths.append(render_segment(spec, tmp_path / f"{spec_hash(spec)}.mkv"))
        seg.append(pre + spec["frames"] + post)
    graph, length = assemble_graph(tl, seg, [])
    out = tmp_path / "out.mp4"
    cmd = [tool("ffmpeg"), "-v", "error", "-y"]
    for p in paths:
        cmd += ["-i", str(p)]
    cmd += ["-filter_complex", graph, "-map", "[vout]", "-c:v", "libx264", "-preset", "ultrafast", str(out)]
    subprocess.run(cmd, check=True)
    n = subprocess.run(
        [
            tool("ffprobe"),
            "-v",
            "error",
            "-count_frames",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_frames,width,height",
            "-of",
            "csv=p=0",
            str(out),
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert n == f"180,320,{length}" and length == 40


def test_font_size_fits_measured_width():
    fs = fit_font_size(FONT, "¡Feliz cumpleaños, Ana!", 900, 200)
    assert ImageFont.truetype(str(FONT), fs).getlength("¡Feliz cumpleaños, Ana!") <= 900
    assert ImageFont.truetype(str(FONT), fs + 1).getlength("¡Feliz cumpleaños, Ana!") > 900


def test_split_two_lines_is_balanced():
    assert split_two_lines("¡Feliz cumpleaños, Ana María!") == ["¡Feliz cumpleaños,", "Ana María!"]
    assert split_two_lines("Siena") == ["Siena"]


def test_scrim_and_mask_assets(workspace):
    s = Image.open(scrim(100, 80, 0.5))
    a = s.getchannel("A")
    assert a.getpixel((50, 0)) < 10 and a.getpixel((50, 40)) > 110  # opaco en el centro, nada en el borde
    m = Image.open(rounded_mask(100, 60, 10))
    assert m.getpixel((0, 0)) == 0 and m.getpixel((50, 30)) == 255  # esquina transparente


def test_long_title_wraps_and_scrims_are_wired(tmp_path, workspace):
    tl = timeline([shot(0, 0, 60, "x")], 60)
    tl.update(
        {
            "template": "vacaciones",
            "format": {**FMT, "width": 1080, "height": 1920},
            "texts": [
                {
                    "kind": "title",
                    "text": "Un viaje inolvidable por la costa portuguesa",
                    "subtitle": "agosto",
                    "start": 0.0,
                    "end": 2.0,
                    "position": "upper",
                }
            ],
        }
    )
    scrims, draws = text_layers(tl, load_config(), tmp_path)
    assert len(scrims) == 1 and scrims[0]["y"] < 1920 * 0.35
    assert "\n" in (tmp_path / "text_0.txt").read_text(encoding="utf-8")  # dos líneas
    assert (tmp_path / "subtitle_0.txt").read_text(encoding="utf-8") == "AGOSTO"  # versalitas en vacaciones
    # Las fuentes, con un nombre sencillo dentro de la carpeta: en Windows no se abrirían en una ruta con tildes
    for draw, name in zip(draws, ("title.ttf", "subtitle.ttf")):
        assert f"fontfile={name}:" in draw and (tmp_path / name).is_file()
    graph, length = assemble_graph(tl, [60], draws, scrims)
    assert "overlay=0:" in graph and "[1:v]" in graph and length == 60


def test_filter_path_survives_windows_drives_and_apostrophes():
    assert filter_path(Path("/x/y.ttf")) == "'/x/y.ttf'"
    assert filter_path(Path("C:/fuentes/y.ttf")) == r"'C\:/fuentes/y.ttf'"
    assert filter_path(Path("/d'Arc/y.ttf")) == r"'/d\'\''Arc/y.ttf'"


@pytest.mark.ffmpeg
def test_titles_with_any_character_are_drawn_as_written(tmp_path, workspace):
    """«%», comillas y barras en el texto, y una ruta que rompería el grafo si no se escapara."""

    def frame(text: str, name: str) -> Image.Image:
        work = tmp_path / name
        work.mkdir()
        tl = {
            "template": "vacaciones",
            "format": {**FMT, "width": 640, "height": 360},
            "texts": [
                {"kind": "title", "text": text, "subtitle": None, "start": 0.0, "end": 2.0, "position": "center"}
            ],
        }
        _, draws = text_layers(tl, load_config(), work)
        out = work / "cuadro.png"
        cmd = [tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=black:s=640x360:r=10:d=2"]
        res = subprocess.run(
            [*cmd, "-vf", draws[0], "-ss", "1", "-frames:v", "1", str(out)], capture_output=True, cwd=work
        )
        assert res.returncode == 0 and not res.stderr, res.stderr.decode()
        return Image.open(out).convert("L")

    blank = Image.new("L", (640, 360))
    odd = frame("100 % d'Or: %{n} a\\b", "o'brien, a=b;[c]")
    plain = frame("100 % d'Or: %{n} a\\b", "normal")
    assert ImageChops.difference(odd, blank).getbbox()
    assert ImageChops.difference(odd, plain).getbbox() is None
    assert ImageChops.difference(plain, frame("100 % d'Or: 10 a\\b", "expandido")).getbbox()
