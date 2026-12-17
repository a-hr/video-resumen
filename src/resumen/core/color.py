"""Color de los clips: de lo que graba el móvil a RGB BT.709."""

from __future__ import annotations

# Nombres de ffprobe → nombres de zscale
PRIMARIES = {
    "bt709": "709",
    "smpte432": "smpte432",
    "smpte431": "smpte431",
    "bt2020": "2020",
    "smpte170m": "170m",
    "bt470bg": "470bg",
}
TRANSFER = {
    "bt709": "709",
    "arib-std-b67": "arib-std-b67",
    "smpte2084": "smpte2084",
    "smpte170m": "601",
    "iec61966-2-1": "iec61966-2-1",
}
MATRIX = {"bt709": "709", "smpte170m": "170m", "bt470bg": "470bg", "bt2020nc": "2020_ncl"}
RANGE = {"pc": "full", "tv": "limited"}


def color_filter(color: dict | None) -> str:
    """Clip → RGB BT.709. HDR (HLG/PQ/Dolby Vision) se tonemapea a SDR para que no salga
    lavado; el SDR del iPhone (primarios P3, rango completo) se convierte bien a BT.709."""
    c = color or {}
    rin = RANGE.get(c.get("range") or "tv", "limited")
    if c.get("hdr"):
        tin = "smpte2084" if c["hdr"] == "pq" else "arib-std-b67"  # Dolby Vision 8.4 = base HLG
        return (
            f"zscale=tin={tin}:pin=2020:min=2020_ncl:rin={rin}:t=linear:npl=100,format=gbrpf32le,"
            f"zscale=p=709,tonemap=tonemap=hable:desat=0,zscale=t=709:m=709:r=full,format=gbrp"
        )
    pin = PRIMARIES.get(c.get("primaries") or "bt709", "709")
    tin = TRANSFER.get(c.get("transfer") or "bt709", "709")
    mi = MATRIX.get(c.get("matrix") or "bt709", "709")
    return f"zscale=pin={pin}:tin={tin}:min={mi}:rin={rin}:p=709:t=709:m=709:r=full,format=gbrp"


def clip_color(info: dict) -> dict:
    """Lo que `color_filter` necesita saber de un clip, a partir de lo que dice ffprobe (`probe_video`)."""
    return {
        "range": info.get("color_range"),
        "primaries": info.get("primaries"),
        "transfer": info.get("transfer"),
        "matrix": info.get("colorspace"),
        "hdr": info.get("hdr"),
    }
