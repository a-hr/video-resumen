"""Escaneo de la carpeta y emparejado de Live Photos (lógica pura, testeable)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

IMAGE_EXT = {".heic", ".heif", ".jpg", ".jpeg", ".png"}
VIDEO_EXT = {".mov", ".mp4", ".m4v"}
_IMAGE_PRIORITY = {".heic": 0, ".heif": 0, ".jpg": 1, ".jpeg": 1, ".png": 2}


@dataclass
class Pairing:
    assets: list[tuple[Path, Path | None]] = field(default_factory=list)  # (imagen, vídeo Live)
    ignored: list[tuple[Path, str]] = field(default_factory=list)  # (fichero, motivo)


def list_files(folder: Path) -> list[Path]:
    """Ficheros de la carpeta (recursivo), sin ocultos."""
    return sorted(
        p
        for p in folder.rglob("*")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(folder).parts)
    )


def pair_live_photos(files: list[Path], content_ids: dict[Path, str | None] | None = None) -> Pairing:
    """Empareja imagen + vídeo con el mismo nombre base (sin distinguir mayúsculas).

    Si ambos traen ContentIdentifier y no coinciden, no se emparejan. Los vídeos que
    quedan sueltos se intentan casar por ContentIdentifier con imágenes sin pareja;
    los que siguen sueltos se ignoran.
    """
    cids = content_ids or {}
    out = Pairing()
    images: list[Path] = []
    videos: list[Path] = []
    for f in files:
        ext = f.suffix.lower()
        if ext in IMAGE_EXT:
            images.append(f)
        elif ext in VIDEO_EXT:
            videos.append(f)
        else:
            out.ignored.append((f, "formato no soportado"))

    by_stem: dict[tuple[Path, str], dict[str, list[Path]]] = defaultdict(lambda: {"img": [], "vid": []})
    for f in images:
        by_stem[(f.parent, f.stem.lower())]["img"].append(f)
    for f in videos:
        by_stem[(f.parent, f.stem.lower())]["vid"].append(f)

    pairs: dict[Path, Path | None] = {}
    loose_videos: list[Path] = []
    for group in by_stem.values():
        imgs = sorted(group["img"], key=lambda p: (_IMAGE_PRIORITY[p.suffix.lower()], p.name))
        vids = sorted(group["vid"], key=lambda p: p.name)
        for img in imgs:
            pairs[img] = None
        if imgs and vids:
            img, vid = imgs[0], vids[0]
            ci, cv = cids.get(img), cids.get(vid)
            if ci and cv and ci != cv:
                loose_videos.extend(vids)
            else:
                pairs[img] = vid
                loose_videos.extend(vids[1:])
        else:
            loose_videos.extend(vids)

    # Segunda pasada: casar por ContentIdentifier aunque el nombre no coincida
    unpaired_by_cid = {cids[i]: i for i, v in pairs.items() if v is None and cids.get(i)}
    for vid in sorted(loose_videos):
        img = unpaired_by_cid.pop(cids.get(vid), None) if cids.get(vid) else None
        if img is not None:
            pairs[img] = vid
        else:
            out.ignored.append((vid, "vídeo suelto: solo se usan los de las Live Photos"))

    out.assets = sorted(pairs.items(), key=lambda kv: (str(kv[0].parent), kv[0].name))
    out.ignored.sort(key=lambda t: str(t[0]))
    return out
