"""Filtros duros: borrosas, oscuras/quemadas, capturas/documentos y fotos sin fecha."""

from __future__ import annotations

import numpy as np

SCREEN_RATIOS = (19.5 / 9, 2.16, 16 / 9)  # lado largo / lado corto de las pantallas de móvil
SCREEN_RATIO_MARGIN = 0.03

REASON_LABELS = {
    "blur": "Borrosa",
    "dark": "Muy oscura",
    "bright": "Quemada",
    "junk": "Captura / documento",
    "accidental": "Foto accidental",
    "undated": "Sin fecha fiable",
    "duplicate": "Duplicada",
    "excluded": "Excluida a mano",
}


def reason(code: str, detail: str = "") -> dict:
    return {"code": code, "label": REASON_LABELS[code], "detail": detail}


def junk_heuristics(a: dict, weights: dict) -> tuple[float, list[str]]:
    """Señales de captura de pantalla / imagen no fotográfica (0–1) y sus motivos."""
    w, h = a.get("width") or 1, a.get("height") or 1
    ratio = max(w, h) / min(w, h)
    no_camera = not a.get("camera")
    signals = {
        "no_camera": (no_camera, "sin cámara en EXIF"),
        "png": (a.get("format") == "PNG", "PNG"),
        "screen_ratio": (
            no_camera and any(abs(ratio - r) < SCREEN_RATIO_MARGIN for r in SCREEN_RATIOS),
            "proporción de pantalla",
        ),
        "from_app": (a.get("from_app"), f"exportada de una app ({a.get('software')})"),
        "undated": (a.get("undated"), "sin fecha EXIF"),
    }
    found = [(weights[name], why) for name, (seen, why) in signals.items() if seen]
    return min(sum(w for w, _ in found), 1.0), [why for _, why in found]


def blur_threshold(blur: list[float], cfg: dict) -> tuple[float, float]:
    """(mediana, umbral): borrosa es la que está entre las peores de la carpeta y además lejos de la mediana."""
    median = float(np.median(blur))
    return median, max(float(np.percentile(blur, 100 - cfg["percentile"])), median + cfg["min_excess"])


def _exposure(quality: dict, cfg: dict) -> list[dict]:
    out = []
    brightness = quality["brightness"]
    if brightness < cfg["dark_brightness"] and quality["dark_frac"] > cfg["dark_fraction"]:
        out.append(reason("dark", f"brillo {brightness:.2f}, {quality['dark_frac']:.0%} negro"))
    if quality["bright_frac"] > cfg["bright_fraction"] or brightness > cfg["bright_brightness"]:
        out.append(reason("bright", f"brillo {brightness:.2f}, {quality['bright_frac']:.0%} blanco"))
    return out


def _junk(a: dict, feats: dict, cfg: dict) -> list[dict]:
    """Captura o documento, según CLIP y las heurísticas."""
    clip = feats["clip"]
    heur, why = junk_heuristics(a, cfg["heuristics"])
    p = clip["junk_prob"]
    # Una cara visible = foto de una persona, aunque haya texto (menú, cartel…) detrás:
    # entonces CLIP solo no basta, tienen que apoyarlo las heurísticas
    biggest_face = max((f[2] * f[3] for f in feats.get("faces", [])), default=0.0)
    clip_alone = p >= cfg["clip_threshold"] and biggest_face < cfg["face_area_veto"]
    if clip_alone or (p >= cfg["combined_clip"] and heur >= cfg["heuristic_threshold"]):
        return [reason("junk", f"CLIP {p:.0%}: «{clip['junk_top']}»" + (f"; {', '.join(why)}" if why else ""))]
    return []


def hard_filters(assets: list[dict], feats: dict[str, dict], cfg: dict) -> dict[str, list[dict]]:
    """Motivos por los que se descarta cada foto (lista vacía = pasa)."""
    fcfg = cfg["filters"]
    out: dict[str, list[dict]] = {a["id"]: [] for a in assets}
    if not assets:
        return out
    blur = [feats[a["id"]]["quality"]["blur_crete_best"] for a in assets]
    median, threshold = blur_threshold(blur, fcfg["blur"])
    for a, b in zip(assets, blur):
        if b >= threshold:
            detail = f"re-blur {b:.2f} (mediana {median:.2f}, umbral {threshold:.2f})"
            out[a["id"]].append(reason("blur", detail))

    for a in assets:
        f, found = feats[a["id"]], out[a["id"]]
        found += _exposure(f["quality"], fcfg["exposure"])
        found += _junk(a, f, fcfg["junk"])
        accidental = f["clip"].get("accidental_prob", 0.0)
        if not f.get("faces") and accidental >= fcfg["accidental_threshold"]:
            found.append(reason("accidental", f"CLIP {accidental:.0%} accidental y sin caras"))
        if fcfg["exclude_undated"] and a.get("undated"):
            found.append(reason("undated", "sin fecha EXIF; la del fichero es la de exportación"))
    return out
