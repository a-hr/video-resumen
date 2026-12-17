"""Análisis: dispositivo, pesos de CLIP, lectura de imágenes y clips dañados."""

import cv2
import numpy as np
import pytest
import torch
from PIL import Image

from resumen.core import paths
from resumen.core.errors import UserError
from resumen.core.images import read_image
from resumen.core.progress import Reporter
from resumen.photos.analyze import pipeline
from resumen.photos.analyze.clip import _has_weights, pick_device
from resumen.photos.analyze.motion import ClipError, live_motion

MODEL = {"clip_model": "ViT-B-32-quickgelu", "clip_pretrained": "openai"}


@pytest.mark.parametrize(
    ("cuda", "mps", "expected"), [(True, False, "cuda"), (False, True, "mps"), (False, False, "cpu")]
)
def test_auto_takes_the_best_available_device(monkeypatch, cuda, mps, expected):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
    monkeypatch.setattr(torch.backends.mps, "is_available", lambda: mps)
    assert pick_device("auto") == expected
    assert pick_device("cpu") == "cpu"
    if not cuda:
        with pytest.raises(UserError, match="cuda"):
            pick_device("cuda")


def test_weights_count_only_when_the_download_finished(workspace):
    assert not _has_weights(MODEL)
    repo = paths.MODELS / "clip" / "models--timm--vit_base_patch32_clip_224.openai"
    (repo / "blobs").mkdir(parents=True)
    (repo / "blobs" / "abc.incomplete").touch()
    assert not _has_weights(MODEL)
    snapshot = repo / "snapshots" / "rev"
    snapshot.mkdir(parents=True)
    (snapshot / "open_clip_model.safetensors").touch()
    assert _has_weights(MODEL)


def test_images_are_read_from_any_path(tmp_path):
    plain, accents = tmp_path / "a.jpg", tmp_path / "ñandú 日本.jpg"
    Image.effect_noise((60, 40), 80).convert("RGB").save(plain)
    accents.write_bytes(plain.read_bytes())
    assert np.array_equal(read_image(str(accents)), cv2.imread(str(plain)))


def test_without_laion_the_analysis_goes_on_but_says_so(monkeypatch):
    def unavailable():
        raise UserError("No se puede descargar.")

    said = []
    rep = Reporter()
    rep.info = said.append
    monkeypatch.setattr(pipeline, "laion_head", unavailable)
    assert pipeline._laion({"laion_aesthetic": True}, rep) is None
    assert "solo con CLIP" in said[0] and "No se puede descargar" in said[0]
    assert pipeline._laion({"laion_aesthetic": False}, rep) is None and len(said) == 1


@pytest.mark.ffmpeg
def test_damaged_clip(tmp_path):
    clip = tmp_path / "roto.mov"
    clip.write_bytes(b"nada")
    with pytest.raises(ClipError):
        live_motion(str(clip), 10)


def test_analysis_needs_the_ingest_first(workspace):
    with pytest.raises(UserError, match="resumen ingest"):
        pipeline.run_analyze("samples/Viaje", Reporter())
