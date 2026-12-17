"""Estado del álbum para la web: el libro, las fotos por escena y las ediciones."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from resumen.album import edits as E
from resumen.album.pdf.pipeline import print_state
from resumen.album.styles import labels, style_name
from resumen.core.config import load_config
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache
from resumen.core.trips import key_of

from .payloads import derived_url


def album_state(folder: Path) -> dict:
    fc = folder_cache(folder)
    story, album = read_json(fc / "story.json"), read_json(fc / "album.json")
    assets = {a["id"]: a for a in read_json(fc / "assets.json")["assets"]}
    cfg = load_config()["album"]
    ed = E.load_edits(folder)
    pdf = print_state(folder, album)  # compara con el libro guardado: antes de tocarlo en `_web_album`
    return {
        "folder": key_of(folder),
        "manual": ed.selection is not None,
        "edited": not ed.is_empty(),
        "edits": ed.model_dump(mode="json"),
        "frames": ed.frames,
        "style": style_name(cfg, ed.style),
        "styles": labels(cfg),
        "chapters": [_chapter(ch) for ch in story["chapters"]],
        "items": _items(story, album, assets, set(ed.selection or ())),
        "album": _web_album(album, key_of(folder)),
        "pdf": pdf and _pdf(pdf, key_of(folder)),
        "limits": {
            "min_pages": cfg["pages"]["min"],
            "max_pages": cfg["pages"]["max"],
            "max_zoom": cfg["layout"]["max_zoom"],
            "max_photos": 2 * cfg["paginate"]["max_photos_page"],
            "dpi_min": album["format"]["dpi_min"],
        },
    }


def web_photo(e: dict) -> None:
    """Las imágenes de una foto del libro (y de su secuencia) por URL, sin la ruta del original."""
    for x in (e, *e["frames"]):
        im = x["image"]
        x["image"] = {
            "thumb": derived_url(im["thumb"]),
            "work": derived_url(im["work"]),
            "width": im["width"],
            "height": im["height"],
        }


def _web_album(album: dict, name: str) -> dict:
    for s in album["spreads"]:
        for e in s["elements"]:
            if e["type"] == "photo":
                web_photo(e)
            elif e.get("base"):
                base = e["base"]
                e["base"] = {
                    "rect": base["rect"],
                    "ground": base["ground"],
                    "svg": f"/api/album/{quote(name, safe='')}/maps/{Path(base['svg']).name}",
                }
    for f in album["style"]["fonts"]:
        f["url"] = f"/api/album/fonts/{Path(f['path']).name}"
    return {k: v for k, v in album.items() if k != "cover"}  # la cubierta solo la usa el PDF


def _items(story: dict, album: dict, assets: dict[str, dict], chosen: set[str]) -> list[dict]:
    roles = {e["photo_id"]: e["role"] for s in album["spreads"] for e in E.photo_elements(s)}
    home = E.home_scenes(story)
    out = []
    for it in story["items"]:
        a = assets[it["id"]]
        chapter, scene = home[it["id"]]
        out.append(
            {
                "id": it["id"],
                "role": roles.get(it["id"]),
                "chosen": it["id"] in chosen,
                "chapter": chapter,
                "scene": scene,
                "reason": next(iter(it["reasons"]), None),
                "score": it["score"]["total"],
                "kind": a["kind"],
                "taken_at": a["taken_at"],
                "width": a["width"],
                "height": a["height"],
                "thumb": derived_url(a["thumb"]),
                "image": derived_url(a["work"]),
            }
        )
    return out


def _chapter(ch: dict) -> dict:
    """Los nombres se guardan con una foto del capítulo o de la escena: los números cambian al editar."""
    return {
        "key": f"chapter:{next(iter(ch['scenes'][0]['members']), '')}",
        "id": ch["id"],
        "name": ch["name"],
        "auto_name": ch.get("auto_name"),
        "dates": ch["dates"],
        "scenes": [
            {
                "key": f"scene:{next(iter(sc['members']), '')}",
                "id": sc["id"],
                "name": sc["name"],
                "auto_name": sc.get("auto_name"),
                "generic": sc["generic"],
                "label": sc["label"],
            }
            for sc in ch["scenes"]
        ],
    }


def _pdf(pdf: dict, name: str) -> dict:
    return {
        "fresh": pdf["fresh"],
        "checks": pdf["checks"],
        "spine_mm": pdf["spine_mm"],
        "files": [{**f, "url": f"/api/album/{quote(name, safe='')}/files/{quote(f['name'])}"} for f in pdf["files"]],
    }
