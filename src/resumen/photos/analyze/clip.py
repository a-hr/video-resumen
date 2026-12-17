"""CLIP (open_clip): embeddings de imagen y texto, y lo que se saca de ellos."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager, nullcontext

import numpy as np

from resumen.core import paths
from resumen.core.cache import FeatureCache
from resumen.core.errors import UserError

LOGIT_SCALE = 100.0


def clip_version(cfg: dict) -> str:
    return f"{cfg['clip_model']}/{cfg['clip_pretrained']}"


def pick_device(wanted: str) -> str:
    """Dónde corre CLIP. «auto»: GPU de NVIDIA, la de un Mac con Apple Silicon o el procesador."""
    import torch

    available = {"cuda": torch.cuda.is_available(), "mps": torch.backends.mps.is_available(), "cpu": True}
    if wanted == "auto":
        return next(d for d, ok in available.items() if ok)
    if not available.get(wanted):
        raise UserError(f"En este equipo no se puede usar analysis.device: {wanted}. Déjalo en «auto».")
    return wanted


def _has_weights(cfg: dict) -> bool:
    """¿Está ya en .cache/models/ ese modelo? (Hugging Face solo enlaza en snapshots/ lo que bajó entero)."""
    import open_clip

    hub = (open_clip.get_pretrained_cfg(cfg["clip_model"], cfg["clip_pretrained"]) or {}).get("hf_hub", "")
    repo = "--".join(hub.split("/")[:2])
    files = (paths.MODELS / "clip" / f"models--{repo}").glob("snapshots/*/*")
    return any(f.suffix in (".safetensors", ".bin", ".pt") for f in files)


@contextmanager
def _without_hub() -> Iterator[None]:
    """Sin consultar a Hugging Face, que de su variable de entorno solo hace caso al importarse."""
    from huggingface_hub import constants

    before, constants.HF_HUB_OFFLINE = constants.HF_HUB_OFFLINE, True
    try:
        yield
    finally:
        constants.HF_HUB_OFFLINE = before


class Clip:
    """Solo se instancia si falta algún embedding en la caché: cargarlo tarda."""

    def __init__(self, cfg: dict, notify: Callable[[str], None] = lambda _: None):
        import open_clip
        import torch

        self.torch = torch
        self.device = pick_device(cfg["device"])
        cached = _has_weights(cfg)
        if not cached:
            notify("Descargando el modelo CLIP (≈600 MB, solo la primera vez)")
        try:
            with _without_hub() if cached else nullcontext():
                self.model, _, self.preprocess = open_clip.create_model_and_transforms(
                    cfg["clip_model"],
                    pretrained=cfg["clip_pretrained"],
                    device=self.device,
                    cache_dir=str(paths.MODELS / "clip"),
                )
        except (OSError, RuntimeError) as e:
            raise UserError(
                f"No se ha podido cargar el modelo CLIP {clip_version(cfg)} ({e}). La primera vez hace falta internet "
                f"y ≈600 MB de disco. Si ya se descargó, borra {paths.rel(paths.MODELS / 'clip')}/ y vuelve a probar."
            ) from e
        self.model.eval()
        self.tokenizer = open_clip.get_tokenizer(cfg["clip_model"])

    def embed_images(self, files: list[str], batch_size: int) -> Iterable[np.ndarray]:
        """Genera embeddings normalizados por lotes."""
        from PIL import Image

        for i in range(0, len(files), batch_size):
            ims = []
            for p in files[i : i + batch_size]:
                with Image.open(p) as im:
                    ims.append(self.preprocess(im.convert("RGB")))
            x = self.torch.stack(ims).to(self.device)
            with self.torch.no_grad():
                f = self.model.encode_image(x).float()
                f = f / f.norm(dim=-1, keepdim=True)
            yield f.cpu().numpy()

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        tok = self.tokenizer(texts).to(self.device)
        with self.torch.no_grad():
            f = self.model.encode_text(tok).float()
            f = f / f.norm(dim=-1, keepdim=True)
        return f.cpu().numpy()


def text_embeddings(texts: list[str], cfg: dict, cache: FeatureCache, get_clip) -> np.ndarray:
    ver = clip_version(cfg)
    keys = [hashlib.sha1(f"{ver}|{t}".encode()).hexdigest()[:20] for t in texts]
    out: list[np.ndarray | None] = [cache.get_array(k, "clip_text", ver) for k in keys]
    missing = [i for i, v in enumerate(out) if v is None]
    if missing:
        embs = get_clip().embed_texts([texts[i] for i in missing])
        for i, e in zip(missing, embs):
            cache.put_array(keys[i], "clip_text", ver, e)
            out[i] = e
    return np.stack(out)


def _softmax(x: np.ndarray) -> np.ndarray:
    x = x - x.max(axis=1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(axis=1, keepdims=True)


def zero_shot(
    emb: np.ndarray, prompts: dict, text_emb: dict[str, np.ndarray], laion: tuple[np.ndarray, float] | None
) -> list[dict]:
    """Escalares por imagen a partir de los embeddings (barato, no se cachea)."""
    photo, junk = text_emb["photo"], text_emb["junk"]
    probs = _softmax(LOGIT_SCALE * emb @ np.vstack([photo, junk]).T)
    junk_probs = probs[:, len(photo) :]
    aes = (emb @ text_emb["aesthetic_positive"].T).mean(1) - (emb @ text_emb["aesthetic_negative"].T).mean(1)
    scene_names = list(prompts["scene"].keys())
    scene = _softmax(LOGIT_SCALE * emb @ text_emb["scene"].T)
    laion_scores = emb @ laion[0] + laion[1] if laion else None
    acc = text_emb.get("accidental")
    acc_probs = (
        _softmax(LOGIT_SCALE * emb @ np.vstack([photo, acc]).T)[:, len(photo) :].sum(1) if acc is not None else None
    )
    out = []
    for i in range(len(emb)):
        out.append(
            {
                "junk_prob": round(float(junk_probs[i].sum()), 4),
                "junk_top": prompts["junk"][int(junk_probs[i].argmax())],
                "accidental_prob": round(float(acc_probs[i]), 4) if acc_probs is not None else 0.0,
                "aesthetic_zs": round(float(aes[i]), 5),
                "aesthetic_laion": round(float(laion_scores[i]), 4) if laion_scores is not None else None,
                "scene": {n: round(float(scene[i, j]), 4) for j, n in enumerate(scene_names)},
            }
        )
    return out
