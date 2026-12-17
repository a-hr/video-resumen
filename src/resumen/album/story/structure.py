"""Del viaje a capítulos (destinos) y escenas (barrios) (puro, testeado)."""

from __future__ import annotations

import statistics
from collections.abc import Callable
from datetime import date, datetime, timedelta

from resumen.core.geo import haversine_km

Gps = dict | None


def day_of(item: dict, start_hour: int) -> date:
    return (datetime.fromisoformat(item["taken_at"]) - timedelta(hours=start_hour)).date()


def fill_gps(items: list[dict], max_gap_s: float) -> list[Gps]:
    """GPS de cada item; si le falta, el de la foto con GPS más cercana en el tiempo (si está cerca)."""
    with_gps = [(it["ts"], it["gps"]) for it in items if it.get("gps")]
    out: list[Gps] = []
    for it in items:
        if it.get("gps"):
            out.append(it["gps"])
            continue
        best = min(with_gps, key=lambda p: abs(p[0] - it["ts"]), default=None)
        out.append(best[1] if best and abs(best[0] - it["ts"]) <= max_gap_s else None)
    return out


def trip_outliers(items: list[dict], gap_days: float, max_fraction: float) -> set[int]:
    """Bloques de fotos separados del grueso del viaje por más de `gap_days` y pequeños.

    Las fijadas (`pinned`) nunca son atípicas.
    """
    if len(items) < 2:
        return set()
    blocks: list[list[int]] = [[0]]
    for i in range(1, len(items)):
        if items[i]["ts"] - items[i - 1]["ts"] > gap_days * 86400:
            blocks.append([i])
        else:
            blocks[-1].append(i)
    if len(blocks) == 1:
        return set()
    main = max(range(len(blocks)), key=lambda b: (len(blocks[b]), -b))
    out: set[int] = set()
    for b, blk in enumerate(blocks):
        if b != main and len(blk) / len(items) < max_fraction:
            out.update(i for i in blk if not items[i].get("pinned"))
    return out


def anchor(idx: list[int], gps: list[Gps]) -> Gps:
    pts = [gps[i] for i in idx if gps[i]]
    if not pts:
        return None
    return {"lat": statistics.median(p["lat"] for p in pts), "lon": statistics.median(p["lon"] for p in pts)}


def build_runs(gps: list[Gps], merge_km: float) -> list[list[int]]:
    """Tramos seguidos en el mismo destino: se corta al alejarse más de `merge_km` del centro
    (mediana) del tramo actual. Las fotos sin GPS se quedan en el tramo en curso."""
    if not gps:
        return []
    runs: list[list[int]] = [[0]]
    for i in range(1, len(gps)):
        center = anchor(runs[-1], gps) if gps[i] else None
        if center and haversine_km(center, gps[i]) > merge_km:
            runs.append([i])
        else:
            runs[-1].append(i)
    return runs


def items_of(ch: dict) -> list[int]:
    return [i for p in ch["parts"] for i in p["items"]]


def base_items(ch: dict) -> list[int]:
    base = [i for p in ch["parts"] if p["kind"] == "base" for i in p["items"]]
    return base or items_of(ch)


def _concat(*chs: dict) -> dict:
    parts: list[dict] = []
    for ch in chs:
        for p in ch["parts"]:
            if parts and parts[-1]["kind"] == p["kind"] and p["kind"] == "base":
                parts[-1] = {"kind": "base", "items": parts[-1]["items"] + p["items"]}
            else:
                parts.append({"kind": p["kind"], "items": list(p["items"])})
    return {"parts": parts}


def _relabel(ch: dict, kind: str) -> dict:
    return {"parts": [{"kind": kind, "items": items_of(ch)}]}


def build_chapters(items: list[dict], gps: list[Gps], cfg: dict) -> list[dict]:
    """Capítulos = destinos en orden cronológico.

    1. Tramos por distancia (`build_runs`).
    2. Un tramo con menos de `min_chapter_photos` no tiene capítulo propio:
       - si está entre dos tramos del mismo destino, es una **excursión** de ese destino;
       - si no, se une al vecino más cercano en el tiempo: como **excursión** si está a menos
         de `excursion_km` de él, y si no como **en ruta** (paradas de camino).
    3. Tramos contiguos del mismo destino se funden (vuelve a pasar tras cada unión).
    Si el viaje vuelve a un destino después de otro capítulo grande, es un capítulo nuevo.

    Devuelve [{"parts": [{"kind": "base"|"excursion"|"transit", "items": [índices]}]}].
    """
    merge_km = cfg["chapter_merge_km"]
    min_photos = cfg["min_chapter_photos"]
    chs = [{"parts": [{"kind": "base", "items": r}]} for r in build_runs(gps, merge_km)]

    def same_dest(a: dict, b: dict) -> bool:
        ga, gb = anchor(base_items(a), gps), anchor(base_items(b), gps)
        return bool(ga and gb and haversine_km(ga, gb) <= merge_km)

    def merge_same() -> None:
        i = 0
        while i < len(chs) - 1:
            if same_dest(chs[i], chs[i + 1]):
                chs[i : i + 2] = [_concat(chs[i], chs[i + 1])]
            else:
                i += 1

    merge_same()
    while len(chs) > 1:
        small = [i for i, c in enumerate(chs) if len(items_of(c)) < min_photos]
        if not small:
            break
        i = min(small, key=lambda k: (len(items_of(chs[k])), k))
        left, right = (i - 1 if i > 0 else None), (i + 1 if i < len(chs) - 1 else None)
        if left is not None and right is not None and same_dest(chs[left], chs[right]):
            chs[left : right + 1] = [_concat(chs[left], _relabel(chs[i], "excursion"), chs[right])]
        else:
            first, last = items_of(chs[i])[0], items_of(chs[i])[-1]
            gap_l = items[first]["ts"] - items[items_of(chs[left])[-1]]["ts"] if left is not None else None
            gap_r = items[items_of(chs[right])[0]]["ts"] - items[last]["ts"] if right is not None else None
            j = left if gap_r is None or (gap_l is not None and gap_l <= gap_r) else right
            ga, gb = anchor(base_items(chs[i]), gps), anchor(base_items(chs[j]), gps)
            near = bool(ga and gb and haversine_km(ga, gb) <= cfg["excursion_km"])
            stop = _relabel(chs[i], "excursion" if near else "transit")
            if j == left:
                chs[left : i + 1] = [_concat(chs[left], stop)]
            else:
                chs[i : right + 1] = [_concat(stop, chs[right])]
        merge_same()
    return chs


def split_scenes(idx: list[int], items: list[dict], gps: list[Gps], cfg: dict) -> list[list[int]]:
    """Cortes de escena dentro de un tramo: hueco de tiempo, cambio de día o desplazamiento."""
    if not idx:
        return []
    gap_s = cfg["scene_gap_minutes"] * 60
    move_s = cfg["scene_move_minutes"] * 60
    scenes: list[list[int]] = [[idx[0]]]
    for prev, cur in zip(idx, idx[1:]):
        dt = items[cur]["ts"] - items[prev]["ts"]
        cut = dt > gap_s or day_of(items[cur], cfg["day_start_hour"]) != day_of(items[prev], cfg["day_start_hour"])
        if not cut and gps[cur] and dt > move_s:
            c = anchor(scenes[-1], gps)
            cut = bool(c and haversine_km(c, gps[cur]) > cfg["scene_km"])
        if cut:
            scenes.append([cur])
        else:
            scenes[-1].append(cur)
    return scenes


def build_scenes(
    chapter: dict,
    items: list[dict],
    gps: list[Gps],
    cfg: dict,
    namer: Callable[[list[int]], str],
    max_scenes: int | None = None,
) -> list[dict]:
    """Escenas de un capítulo: [{"kind", "items", "name"}] en orden cronológico.

    - Excursiones y tramos en ruta son una escena cada uno.
    - En la parte principal: cortes (`split_scenes`), se nombran, y se funden las contiguas
      con el mismo nombre y las diminutas (< `min_scene_photos`) con su vecina más cercana
      en el tiempo. Si hay más de `max_scenes`, se funden las de menor hueco entre ellas.
    """
    out: list[dict] = []
    for part in chapter["parts"]:
        if part["kind"] != "base":
            out.append({"kind": part["kind"], "items": list(part["items"]), "name": namer(part["items"])})
            continue
        scenes = [{"kind": "base", "items": s, "name": namer(s)} for s in split_scenes(part["items"], items, gps, cfg)]
        out.extend(_tidy(scenes, items, cfg["min_scene_photos"], namer))

    if max_scenes is not None:
        max_scenes = max(1, max_scenes)
        while len(out) > max_scenes:
            pairs = [k for k in range(len(out) - 1) if out[k]["kind"] == out[k + 1]["kind"] == "base"]
            if not pairs:
                break
            k = min(pairs, key=lambda k: (items[out[k + 1]["items"][0]]["ts"] - items[out[k]["items"][-1]]["ts"], k))
            merged = out[k]["items"] + out[k + 1]["items"]
            out[k : k + 2] = [{"kind": "base", "items": merged, "name": namer(merged)}]
    return out


def _tidy(scenes: list[dict], items: list[dict], min_photos: int, namer: Callable[[list[int]], str]) -> list[dict]:
    changed = True
    while changed and len(scenes) > 1:
        changed = False
        for k in range(len(scenes) - 1):  # mismo nombre seguido → una sola escena
            if scenes[k]["name"] == scenes[k + 1]["name"]:
                scenes[k : k + 2] = [
                    {"kind": "base", "items": scenes[k]["items"] + scenes[k + 1]["items"], "name": scenes[k]["name"]}
                ]
                changed = True
                break
        if changed:
            continue
        small = [k for k, s in enumerate(scenes) if len(s["items"]) < min_photos]
        if small:
            k = min(small, key=lambda k: (len(scenes[k]["items"]), k))
            gl = (items[scenes[k]["items"][0]]["ts"] - items[scenes[k - 1]["items"][-1]]["ts"]) if k > 0 else None
            gr = (
                (items[scenes[k + 1]["items"][0]]["ts"] - items[scenes[k]["items"][-1]]["ts"])
                if k < len(scenes) - 1
                else None
            )
            j = k - 1 if gr is None or (gl is not None and gl <= gr) else k + 1
            a, b = min(j, k), max(j, k)
            merged = scenes[a]["items"] + scenes[b]["items"]
            big = scenes[j]  # la grande da el nombre, salvo que se recalcule mejor
            name = namer(merged) or big["name"]
            scenes[a : b + 1] = [{"kind": "base", "items": merged, "name": name}]
            changed = True
    return scenes
