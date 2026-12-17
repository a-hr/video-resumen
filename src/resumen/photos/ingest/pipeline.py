"""Etapa 1: ingesta → .cache/<carpeta>/assets.json"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timezone
from pathlib import Path

from resumen.core import paths
from resumen.core.config import load_config
from resumen.core.errors import UserError
from resumen.core.jsonio import write_json
from resumen.core.parallel import process_pool, workers
from resumen.core.paths import absolute, file_key, folder_cache, rel
from resumen.core.progress import Reporter

from .derive import UnreadableImage, derive
from .exif import parse_taken_at, probe_video, read_exif
from .ids import photo_ids
from .places import place_names
from .scan import list_files, pair_live_photos


def run_ingest(folder: Path | str, rep: Reporter) -> dict:
    cfg = load_config()["ingest"]
    folder = absolute(folder)
    if not folder.is_dir():
        raise UserError(f"No existe la carpeta {folder}. Pon las fotos en samples/<nombre del viaje>.")
    cache = folder_cache(folder)
    files = list_files(folder)

    with rep.stage(f"EXIF de {len(files)} ficheros"):
        exif = read_exif(files)
    pairing = pair_live_photos(files, {f: exif.get(f, {}).get("ContentIdentifier") for f in files})
    tz = _usual_timezone([exif.get(img, {}) for img, _ in pairing.assets])
    ids = photo_ids([img for img, _ in pairing.assets], folder)
    assets = [_asset(ids[img], img, vid, exif.get(img, {}), tz, cfg) for img, vid in pairing.assets]
    ignored = [{"file": rel(f), "reason": r} for f, r in pairing.ignored]

    assets, unreadable = _derive_all(assets, cfg, rep)
    if not assets:
        raise UserError(f"En «{folder.name}» no hay fotos que se puedan leer (valen HEIC, JPG y PNG).")
    broken_clips = _probe_clips(assets, cfg, rep)
    _add_places(assets, rep)

    assets.sort(key=lambda a: (a["ts"], a["id"]))
    ignored = sorted(ignored + unreadable + broken_clips, key=lambda i: i["file"])
    doc = {
        "folder": rel(folder),
        "name": folder.name,
        "created": datetime.now().astimezone().isoformat(),
        "assets": assets,
        "ignored": ignored,
        "stats": _stats(len(files), assets, ignored),
        "timings": dict(rep.timings),
    }
    write_json(cache / "assets.json", doc)
    return doc


def _usual_timezone(exifs: list[dict]) -> timezone | None:
    """La zona horaria de casi todas, para las fechas EXIF que no la traen."""
    taken = (parse_taken_at(e)[0] for e in exifs)
    offsets = Counter(dt.utcoffset() for dt in taken if dt is not None and dt.tzinfo is not None)
    return timezone(offsets.most_common(1)[0][0]) if offsets else None


def _asset(aid: str, img: Path, vid: Path | None, exif: dict, tz: timezone | None, cfg: dict) -> dict:
    dt, source = parse_taken_at(exif)
    undated = dt is None
    if undated:
        dt = datetime.fromtimestamp(img.stat().st_mtime).astimezone()
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=tz) if tz else _local_time(dt)
    key = file_key(img)
    lat, lon = exif.get("GPSLatitude"), exif.get("GPSLongitude")
    software = str(exif.get("Software") or "") or None
    return {
        "id": aid,
        "kind": "live" if vid else "photo",
        "image": rel(img),
        "video": rel(vid) if vid else None,
        "key": key,
        "video_key": file_key(vid) if vid else None,
        "format": (exif.get("FileType") or img.suffix.lstrip(".")).upper(),
        "taken_at": dt.isoformat(),
        "ts": dt.timestamp(),
        "date_source": "mtime" if undated else source,
        "undated": undated,
        "gps": {"lat": lat, "lon": lon} if lat is not None and lon is not None else None,
        "camera": " ".join(x for x in (exif.get("Make"), exif.get("Model")) if x) or None,
        "lens": exif.get("LensModel"),
        "software": software,
        "from_app": bool(software and any(s in software.lower() for s in cfg["apps"])),
        "orientation_exif": exif.get("Orientation"),
        "content_id": exif.get("ContentIdentifier"),
        "thumb": rel(paths.DERIVED / f"{key}_t.jpg"),
        "work": rel(paths.DERIVED / f"{key}_w.jpg"),
    }


def _local_time(dt: datetime) -> datetime:
    """Con la zona de este equipo. Windows no la sabe antes de 1970 (la fecha de una cámara sin reloj)."""
    try:
        return dt.astimezone()
    except OSError:
        return dt.replace(tzinfo=UTC)


def _derive_all(assets: list[dict], cfg: dict, rep: Reporter) -> tuple[list[dict], list[dict]]:
    """Miniaturas y versiones de trabajo. Devuelve (fotos con su tamaño, ficheros que no se pueden leer)."""
    paths.DERIVED.mkdir(parents=True, exist_ok=True)
    good, bad = [], []
    sizes = cfg["thumb_size"], cfg["work_size"], cfg["jpeg_quality"]
    with (
        rep.stage(f"Miniaturas y versiones de trabajo ({len(assets)} fotos)"),
        process_pool(cfg["workers"]) as pool,
    ):
        futs = [pool.submit(derive, *(str(absolute(a[k])) for k in ("image", "thumb", "work")), *sizes) for a in assets]
        for a, fut in zip(assets, rep.track(futs, len(futs), "Derivados")):
            try:
                good.append({**a, **fut.result()})
            except UnreadableImage:
                bad.append({"file": a["image"], "reason": "imagen dañada o que no se puede leer"})
                if a["video"]:
                    bad.append({"file": a["video"], "reason": "su foto no se puede leer"})
    return good, bad


def _probe_clips(assets: list[dict], cfg: dict, rep: Reporter) -> list[dict]:
    """Añade los datos del clip a cada Live Photo. Con el clip dañado, se queda en foto fija."""
    lives = [a for a in assets if a["video"]]
    broken = []
    with (
        rep.stage(f"Clips de {len(lives)} Live Photos"),
        ThreadPoolExecutor(workers(cfg["workers"])) as pool,
    ):
        for a, info in zip(lives, pool.map(lambda a: probe_video(absolute(a["video"])), lives)):
            if info["codec"] and info["duration"] > 0:
                a["live"] = info
            else:
                broken.append({"file": a["video"], "reason": "clip dañado: se usa solo la foto"})
                a.update(kind="photo", video=None, video_key=None)
    return broken


def _add_places(assets: list[dict], rep: Reporter) -> None:
    with rep.stage("Lugares (geocodificación offline)"):
        with_gps = [a for a in assets if a["gps"]]
        for a, place in zip(with_gps, place_names([(a["gps"]["lat"], a["gps"]["lon"]) for a in with_gps])):
            a["place"] = place


def _stats(n_files: int, assets: list[dict], ignored: list[dict]) -> dict:
    lives = [a for a in assets if a["video"]]
    return {
        "files": n_files,
        "photos": len(assets),
        "live": len(lives),
        "undated": sum(a["undated"] for a in assets),
        "with_gps": sum(a["gps"] is not None for a in assets),
        "hdr_clips": sum(1 for a in lives if a["live"]["hdr"]),
        "ignored": len(ignored),
    }
