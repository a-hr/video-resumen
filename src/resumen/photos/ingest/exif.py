"""Lectura de metadatos con exiftool y ffprobe."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from resumen.core.errors import UserError
from resumen.core.tools import run_tool, tool

EXIF_TAGS = [
    "FileType",
    "ImageWidth",
    "ImageHeight",
    "Orientation",
    "DateTimeOriginal",
    "OffsetTimeOriginal",
    "SubSecTimeOriginal",
    "CreateDate",
    "GPSLatitude",
    "GPSLongitude",
    "GPSAltitude",
    "Make",
    "Model",
    "LensModel",
    "Software",
    "ContentIdentifier",
]


def read_exif(files: list[Path], chunk: int = 200) -> dict[Path, dict]:
    """EXIF de muchos ficheros con pocas llamadas a exiftool (salida numérica).

    Las rutas van por la entrada estándar: en Windows una línea de órdenes no puede ser tan larga.
    """
    cmd = [tool("exiftool"), "-json", "-n", "-api", "largefilesupport=1", *(f"-{t}" for t in EXIF_TAGS)]
    cmd += ["-charset", "filename=utf8", "-@", "-"]
    out: dict[Path, dict] = {}
    for i in range(0, len(files), chunk):
        res = run_tool(cmd, input="".join(f"{f}\n" for f in files[i : i + chunk]))
        try:
            # El código 1 solo dice que algún fichero suelto ha fallado: lo que cuenta es que haya respuesta
            found = json.loads(res.stdout)
        except json.JSONDecodeError as e:
            raise UserError(
                f"exiftool no ha podido leer los datos de las fotos: {res.stderr.strip()[-500:] or res.returncode}. "
                "Compruébalo con `uv run resumen doctor`."
            ) from e
        out.update((Path(d["SourceFile"]), d) for d in found)
    return out


def _parse_offset(s: str | None) -> timezone | None:
    if not s or len(s) < 6 or s[0] not in "+-":
        return None
    try:
        sign = 1 if s[0] == "+" else -1
        h, m = int(s[1:3]), int(s[4:6])
        return timezone(sign * timedelta(hours=h, minutes=m))
    except ValueError:
        return None


def parse_taken_at(e: dict) -> tuple[datetime | None, str]:
    """(fecha, origen). Origen: 'exif', 'exif_create' o 'none'. Con zona horaria si la hay."""
    for tag, source in (("DateTimeOriginal", "exif"), ("CreateDate", "exif_create")):
        raw = e.get(tag)
        if not raw or not isinstance(raw, str) or raw.startswith("0000"):
            continue
        try:
            dt = datetime.strptime(raw[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            continue
        sub = str(e.get("SubSecTimeOriginal") or "")
        if source == "exif" and sub.isdigit():
            dt = dt.replace(microsecond=int(sub[:6].ljust(6, "0")))
        tz = _parse_offset(e.get("OffsetTimeOriginal")) if source == "exif" else None
        return (dt.replace(tzinfo=tz) if tz else dt), source
    return None, "none"


def probe_video(path: Path) -> dict:
    """Formato, color y HDR del vídeo (HLG, PQ o Dolby Vision)."""
    cmd = [
        tool("ffprobe"),
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=codec_name,width,height,pix_fmt,color_range,color_transfer,color_primaries,"
        "color_space,r_frame_rate,avg_frame_rate,duration:stream_side_data",
        "-of",
        "json",
        str(path),
    ]
    res = run_tool(cmd)
    s = (json.loads(res.stdout or "{}").get("streams") or [{}])[0]
    side = s.get("side_data_list", [])
    dovi = any("DOVI" in sd.get("side_data_type", "") for sd in side)
    rotation = next((int(sd["rotation"]) for sd in side if "rotation" in sd), 0)
    trc = s.get("color_transfer") or ""
    hdr = "dolby_vision" if dovi else {"arib-std-b67": "hlg", "smpte2084": "pq"}.get(trc)
    num, _, den = (s.get("avg_frame_rate") or "0/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 0.0
    w, h = s.get("width") or 0, s.get("height") or 0
    if abs(rotation) in (90, 270):
        w, h = h, w
    return {
        "codec": s.get("codec_name"),
        "width": w,
        "height": h,
        "rotation": rotation,
        "duration": float(s.get("duration") or 0),
        "fps": round(fps, 3),
        "pix_fmt": s.get("pix_fmt"),
        "color_range": s.get("color_range"),
        "transfer": trc or None,
        "primaries": s.get("color_primaries"),
        "colorspace": s.get("color_space"),
        "hdr": hdr,
    }
