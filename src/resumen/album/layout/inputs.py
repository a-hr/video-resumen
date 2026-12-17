"""Lo que la maqueta lee de la caché de la carpeta, y el valor de cada foto."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from resumen.album.crop.cache import CropCache, photo_inputs
from resumen.album.edits.document import Edits, load_edits
from resumen.album.live import use_frames
from resumen.album.pagination.model import PhotoIn
from resumen.album.styles import style_name, styled
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache

NEEDED = ("story", "assets", "analysis", "album_features")


class LayoutError(UserError):
    """Un álbum que no se puede maquetar por sus datos."""


@dataclass(frozen=True)
class BookInputs:
    """Estructura, fotos y ajustes del álbum, con los fotogramas que eligió el usuario ya puestos."""

    cache: Path  # carpeta del álbum en .cache/
    edits: Edits
    style: str
    cfg: dict  # sección `album` con el estilo aplicado
    story: dict
    assets: dict[str, dict]
    items: dict[str, dict]  # las fotos de story.json por id
    analysis: dict
    features: dict
    live_t: dict[str, float]  # fotos que son un fotograma de su Live Photo

    @property
    def editing(self) -> bool:
        """Se parte de un libro ya hecho: cada capítulo conserva sus pliegos y gana los que pidan sus
        fotos sueltas, en vez de seguir el reparto de story.json."""
        return any(not lk.pinned for lk in self.edits.spreads) and not self.edits.pages

    def pinned(self, photo_id: str | None) -> bool:
        return bool(photo_id) and (self.items.get(photo_id) or {}).get("override") == "pinned"

    def aspect(self, photo_id: str) -> float:
        a = self.assets[photo_id]
        return a["width"] / a["height"]

    def values(self, chapter: dict, extra: Iterable[str] = ()) -> dict[str, float]:
        """Importancia 0–1 de las fotos de un capítulo (y de las de `extra`)."""
        ids = {i for sc in chapter["scenes"] for i in sc["selected"] + sc["reserves"]} | set(extra)
        scores = {i: self.items[i]["score"]["total"] for i in ids if (self.items.get(i) or {}).get("score")}
        ranked = [sc["ranked"] + sc["reserves"] for sc in chapter["scenes"]]
        return photo_values(scores, ranked, float(self.cfg["layout"]["value_score"]))

    def photo_in(self, photo_id: str, value: float, chapter: dict, scene: dict, *, must: bool, pinned: bool) -> PhotoIn:
        """Una foto tal como la pide la paginación."""
        palette = (self.features.get("features", {}).get(photo_id) or {}).get("palette")
        return PhotoIn(
            id=photo_id,
            scene=scene["id"],
            ts=float(self.assets[photo_id].get("ts") or 0.0),
            value=value,
            must=must,
            pinned=pinned,
            aspect=self.aspect(photo_id),
            lab=tuple(palette["lab"]) if palette else None,
            label_scene=bool(chapter.get("show_scenes")) and not scene.get("generic"),
        )

    def crops(self, ids: Iterable[str] | None = None) -> CropCache:
        shots = self.assets.values() if ids is None else [self.assets[i] for i in ids]
        return CropCache(photo_inputs(shots, self.analysis, self.features), self.cfg.get("crop"))


def load_inputs(folder: Path | str, edits: Edits | None = None) -> BookInputs:
    """Lee la caché de la carpeta. `edits`: ediciones por guardar (por defecto, las guardadas)."""
    fc = folder_cache(folder)
    if missing := [f"{n}.json" for n in NEEDED if not (fc / f"{n}.json").exists()]:
        raise LayoutError(
            f"Faltan {', '.join(missing)} en {fc}: "
            "ejecuta antes `uv run resumen prepare` y `uv run resumen album story`."
        )
    edits = edits or load_edits(folder, fc)
    acfg = load_config()["album"]
    story, assets, analysis, features = (read_json(fc / f"{n}.json") for n in NEEDED)
    shots, analysis, features, live_t = use_frames(edits.frames, assets["assets"], analysis, features)
    return BookInputs(
        cache=fc,
        edits=edits,
        style=style_name(acfg, edits.style),
        cfg=styled(acfg, edits.style),
        story=story,
        assets={a["id"]: a for a in shots},
        items={it["id"]: it for it in story["items"]},
        analysis=analysis,
        features=features,
        live_t=live_t,
    )


def photo_values(scores: dict[str, float], ranked: list[list[str]], score_weight: float) -> dict[str, float]:
    """Importancia 0–1 de cada foto del capítulo para la maqueta (las mejores, huecos grandes).

    Mezcla la puntuación normalizada dentro del capítulo (`score_weight`) con el orden de elección
    en su escena: la primera elegida de cada una es la que mejor la cuenta.
    """
    if not scores:
        return {}
    lo, hi = min(scores.values()), max(scores.values())
    span = (hi - lo) or 1.0
    rank_score = {i: 1.0 - r / len(order) for order in ranked for r, i in enumerate(order)}
    return {
        i: round(score_weight * (s - lo) / span + (1 - score_weight) * rank_score.get(i, 0.0), 4)
        for i, s in scores.items()
    }
