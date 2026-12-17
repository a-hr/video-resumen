"""El libro de una carpeta: crearlo, rehacerlo y editarlo. Lo usan la API y la línea de órdenes.

El libro se reconstruye siempre entero desde `album_overrides.json` (≈1 s con 600 fotos). Quien
llame desde varios hilos tiene que evitar que dos rehagan a la vez el libro de la misma carpeta.
"""

from __future__ import annotations

from pathlib import Path

from resumen.core.config import check_option, load_config
from resumen.core.errors import UserError
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache
from resumen.core.progress import Reporter
from resumen.core.trips import given_name
from resumen.photos.folders import in_cache

from .edits import (
    LAYOUT_ONLY,
    BestLayout,
    Edits,
    HeldSpread,
    Include,
    Op,
    SetStyle,
    apply_op,
    load_edits,
    save_edits,
    sync_book,
)

NEEDED = ("assets.json", "analysis.json", "album_features.json", "story.json", "album.json")


def is_built(folder: Path | str) -> bool:
    return in_cache(folder, *NEEDED)


def rebuild(folder: Path | str, rep: Reporter | None = None, story: bool = True, fmt: str | None = None) -> dict:
    """Estructura (si hace falta) y maqueta. En manual, guarda en las ediciones el libro que ha quedado."""
    from .layout.pipeline import run_layout
    from .story.pipeline import run_story

    rep = rep or Reporter()
    if story:
        run_story(folder, rep)
    album = run_layout(folder, rep, fmt)
    before = load_edits(folder)
    after = before.model_copy(deep=True)
    sync_book(after, read_json(folder_cache(folder) / "story.json"), album)
    if after != before:
        save_edits(folder, after)
    return album


def refresh_old(folder: Path | str) -> None:
    """Rehace, con sus ediciones, el libro al que le falta lo que necesita la web (es de una versión
    anterior), que cuenta con fotos que ya no están (se quitaron de la carpeta y se volvió a analizar) o
    que lleva otro nombre del viaje."""
    fc = folder_cache(folder)
    story, album = read_json(fc / "story.json"), read_json(fc / "album.json")
    photos = {a["id"] for a in read_json(fc / "assets.json")["assets"]}
    gone = any(it["id"] not in photos for it in story["items"])
    maps = [e for s in album["spreads"] for e in s["elements"] if e["type"] == "map"]
    name = given_name(folder)
    renamed = name is not None and story["trip"].get("auto_title") != name
    if gone or renamed or "manual" not in story or "name" not in album["style"] or any("base" not in e for e in maps):
        rebuild(folder)


def replace_edits(folder: Path | str, new: Edits, story: bool = True) -> None:
    """Pone un documento de ediciones entero y rehace el libro; si no sale, todo queda como estaba."""
    old = load_edits(folder)
    save_edits(folder, new)
    try:
        rebuild(folder, story=story)
    except Exception as e:
        save_edits(folder, old)
        rebuild(folder)
        if isinstance(e, UserError):  # lo demás es un fallo del programa: con su traza
            raise UserError(f"No se puede montar el álbum así: {e}") from e
        raise


def edit(folder: Path | str, ops: list[Op]) -> None:  # type: ignore[valid-type]
    """Aplica ediciones al libro. Varias a la vez, solo si son de poner y quitar fotos."""
    if len(ops) > 1 and not all(isinstance(op, Include) for op in ops):
        raise UserError("Estas ediciones van de una en una")
    cfg = load_config()["album"]
    for op in ops:
        if isinstance(op, SetStyle):
            check_option("el estilo", op.value, cfg["styles"])
    refresh_old(folder)
    fc = folder_cache(folder)
    story, album = read_json(fc / "story.json"), read_json(fc / "album.json")
    old = new = load_edits(folder)
    for op in ops:
        new = apply_op(
            new,
            op,
            story,
            album,
            _best_layout(folder, new),
            roomy=int(2 * cfg["pages"]["dense_photos_per_page"]),
            same_shape=cfg["layout"]["same_shape"],
        )
    if new == old:
        return
    changes_mode = (old.selection is None) != (new.selection is None)
    replace_edits(folder, new, story=changes_mode or not all(isinstance(op, LAYOUT_ONLY) for op in ops))


def set_style(folder: Path | str, style: str) -> None:
    """Deja el estilo guardado en el álbum, sin rehacerlo."""
    check_option("el estilo", style, load_config()["album"]["styles"])
    save_edits(folder, load_edits(folder).model_copy(update={"style": style}))


def _best_layout(folder: Path | str, ed: Edits) -> BestLayout:
    from .layout.alternatives import spread_alternatives

    def best(ids: list[str]) -> HeldSpread | None:
        got = spread_alternatives(folder, ids, limit=1, edits=ed)
        return HeldSpread(templates=got[0]["templates"], pages=got[0]["pages"]) if got else None

    return best
