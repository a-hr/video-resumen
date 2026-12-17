"""Lo que se espera de un capítulo bien paginado, y de los de un viaje de verdad."""

import json
import time
from dataclasses import replace
from pathlib import Path

import pytest
from support.chapters import (
    ACFG,
    CFG,
    CROP_CFG,
    FACE,
    LANDSCAPE,
    PORTRAIT,
    SPEC,
    make,
    page_photos,
    placed_ids,
    scenes_by_spread,
)

from resumen.album.crop.cache import CropCache, photo_inputs
from resumen.album.geometry.spec import spec_from_config
from resumen.album.pagination.model import PhotoIn
from resumen.album.pagination.solve import paginate


def test_scene_that_fits_a_spread_is_not_split():
    photos, crops = make(
        [
            ("2.1", 4, PORTRAIT, [], True),
            ("2.2", 5, PORTRAIT, FACE, True),
            ("2.3", 3, PORTRAIT, [], True),
            ("2.4", 4, PORTRAIT, [], True),
        ]
    )
    plan = paginate(photos, 4, 2, SPEC, crops, CFG)
    for scene, spreads in scenes_by_spread(plan, photos).items():
        assert len(spreads) == 1, (scene, spreads)


def test_labeled_scene_starts_on_a_page_with_header():
    photos, crops = make(
        [
            ("3.1", 5, PORTRAIT, [], True),
            ("3.2", 4, PORTRAIT, [], True),
            ("3.3", 6, PORTRAIT, [], True),
            ("3.4", 3, PORTRAIT, [], True),
        ]
    )
    plan = paginate(photos, 4, 8, SPEC, crops, CFG)
    for sp in plan.spreads:
        for pp in sp.page_plans:
            if pp.scene_starts:
                assert pp.header is not None, (sp.pages, sp.template, pp.template)
                assert len(pp.scene_starts) == 1


def test_faces_never_cut_nor_in_the_fold_when_avoidable():
    # Apaisadas con la cara en un extremo (en un hueco vertical se cortaría) y verticales con
    # la cara arriba del todo y al borde (a sangre, cerca del corte)
    edge = [[0.04, 0.35, 0.14, 0.2, 0.9]]
    top = [[0.62, 0.02, 0.2, 0.14, 0.9]]
    photos, crops = make(
        [
            ("1.1", 4, LANDSCAPE, edge, True),
            ("1.2", 4, PORTRAIT, top, True),
            ("1.3", 4, LANDSCAPE, FACE, True),
            ("1.4", 4, PORTRAIT, edge, True),
        ]
    )
    plan = paginate(photos, 4, 2, SPEC, crops, CFG)
    for sp in plan.spreads:
        for pp in sp.page_plans:
            for pl in pp.placements:
                assert pl.crop.faces_cut == 0, (pl.photo, sp.template or pp.template)
                assert pl.crop.faces_in_band == 0, (pl.photo, sp.template or pp.template)


def test_strong_photos_get_the_big_slots():
    values = [0.95, 0.1, 0.2, 0.15, 0.3, 0.25, 0.9, 0.2]
    photos, crops = make([("1.1", 8, PORTRAIT, [], True)], values=values)
    plan = paginate(photos, 1, 2, SPEC, crops, CFG)
    for pp in plan.spreads[0].page_plans:
        if len(pp.placements) > 1:
            by_area = sorted(pp.placements, key=lambda pl: -pl.rect[2] * pl.rect[3])
            v = {p.id: p.value for p in photos}
            assert v[by_area[0].photo] == max(v[pl.photo] for pl in pp.placements)


def test_one_photo_per_page_when_there_are_just_enough():
    photos, crops = make([("1.1", 3, PORTRAIT, [], True), ("1.2", 3, PORTRAIT, FACE, True)])
    plan = paginate(photos, 3, 4, SPEC, crops, CFG)
    assert not plan.skipped
    assert sorted(placed_ids(plan)) == sorted(p.id for p in photos)
    for sp in plan.spreads:
        assert sum(len(pp.placements) for pp in sp.page_plans) == (1 if sp.template else 2)


def test_many_photos_use_dense_pages_and_leave_reserves_out():
    photos, crops = make(
        [
            ("1.1", 9, PORTRAIT, [], True),
            ("1.2", 8, PORTRAIT, [], False),
            ("1.3", 9, PORTRAIT, [], True),
            ("1.4", 8, PORTRAIT, [], False),
        ]
    )
    plan = paginate(photos, 2, 2, SPEC, crops, CFG)
    assert not plan.skipped  # 18 elegidas en 4 páginas: caben
    assert not plan.reserves_used  # (con 24 huecos, «< 16» no comprobaba nada)
    assert max(len(pg) for pg in page_photos(plan)) >= 4  # maquetas densas


def test_too_many_photos_skip_the_weakest_chosen_ones():
    photos, crops = make([("1.1", 30, PORTRAIT, [], True)])
    plan = paginate(photos, 1, 2, SPEC, crops, CFG)
    assert len(placed_ids(plan)) <= 2 * CFG["max_photos_page"]
    assert len(plan.skipped) >= 30 - 2 * CFG["max_photos_page"]
    v = {p.id: p.value for p in photos}
    kept = [v[i] for i in placed_ids(plan)]
    assert sum(kept) / len(kept) > sum(v[i] for i in plan.skipped) / len(plan.skipped)


def test_very_wide_photo_without_faces_gets_a_panorama():
    photos, crops = make([("1.1", 4, PORTRAIT, FACE, True)])
    pano = PhotoIn(
        id="PANO",
        scene="1.2",
        ts=99.0,
        value=0.95,
        must=True,
        pinned=False,
        aspect=3.0,
        lab=(60.0, 0.0, 5.0),
        label_scene=True,
    )
    crops._photos = {**crops._photos, "PANO": {"width": 9000, "height": 3000, "faces": [], "saliency": None}}
    rest, crops2 = make([("1.3", 4, PORTRAIT, [], True)])
    rest = [replace(p, id=f"R{p.id}", ts=100.0 + p.ts) for p in rest]
    crops._photos.update({f"R{k}": v for k, v in crops2._photos.items()})
    plan = paginate(photos + [pano] + rest, 3, 2, SPEC, crops, CFG)
    pano_spread = [sp for sp in plan.spreads if "PANO" in [pl.photo for pp in sp.page_plans for pl in pp.placements]]
    assert len(pano_spread) == 1 and pano_spread[0].template in ("s1-panorama", "s1-panorama-bleed")
    pl = pano_spread[0].page_plans[0].placements[0]
    assert pl.pages == pano_spread[0].pages and pl.crop.kept > 0.8


def test_contain_frames_keep_the_photo_aspect():
    photos, crops = make([("1.1", 2, (2316, 4117), [], True), ("1.2", 2, PORTRAIT, [], True)])
    plan = paginate(photos, 2, 2, SPEC, crops, CFG)
    asp = {p.id: p.aspect for p in photos}
    for sp in plan.spreads:
        for pp in sp.page_plans:
            for pl in pp.placements:
                assert abs(pl.dpi - crops.dpi(pl.photo, pl.crop, pl.rect[2], pl.rect[3])) < 1e-6
                if pl.fit == "contain":
                    assert pl.crop.kept == 1.0 and abs(pl.rect[2] / pl.rect[3] - asp[pl.photo]) < 1e-6
                else:
                    assert (
                        abs(
                            pl.rect[2] / pl.rect[3]
                            - pl.crop.rect[2] * crops.size(pl.photo)[0] / (pl.crop.rect[3] * crops.size(pl.photo)[1])
                        )
                        < 1e-3
                    )


def _real_chapters(fc: Path):
    names = ("story.json", "assets.json", "analysis.json", "album_features.json")
    story, assets_doc, analysis, feats = (json.loads((fc / n).read_text(encoding="utf-8")) for n in names)
    assets = {a["id"]: a for a in assets_doc["assets"]}
    items = {it["id"]: it for it in story["items"]}
    lab = {i: tuple(f["palette"]["lab"]) for i, f in feats.get("features", {}).items() if f.get("palette")}
    roles = {story.get("cover"), story.get("closer")}
    chapters = []
    for ch in story["chapters"]:
        scores = {
            i: (items.get(i) or {}).get("score", {}).get("total", 0.5)
            for sc in ch["scenes"]
            for i in sc["selected"] + sc["reserves"]
        }
        lo, hi = min(scores.values(), default=0), max(scores.values(), default=1)
        photos = []
        for sc in ch["scenes"]:
            order = sc["ranked"] + sc["reserves"]
            for i, must in [(i, True) for i in sc["selected"]] + [(i, False) for i in sc["reserves"]]:
                if i in roles or i == ch.get("hero") or i not in assets:
                    continue
                a = assets[i]
                rank = 1 - order.index(i) / max(1, len(order)) if i in order else 0.0
                v = 0.6 * (scores[i] - lo) / ((hi - lo) or 1) + 0.4 * rank
                photos.append(
                    PhotoIn(
                        id=i,
                        scene=sc["id"],
                        ts=float(a.get("ts") or 0),
                        value=v,
                        must=must,
                        pinned=False,
                        aspect=a["width"] / a["height"],
                        lab=lab.get(i),
                        label_scene=bool(ch.get("show_scenes")) and not sc.get("generic"),
                    )
                )
        photos.sort(key=lambda p: (p.ts, p.id))
        spreads = max(1, min(ch["spreads"] - 1, len(photos) // 2))
        chapters.append((photos, spreads))
    crops = CropCache(photo_inputs(assets_doc["assets"], analysis, feats), CROP_CFG)
    return chapters, crops, ACFG.get("paginate")


@pytest.mark.local
@pytest.mark.slow
def test_real_trip_is_fast_and_clean(real_cache):
    """Un viaje de unas 100 fotos con reservas: en un momento, sin caras cortadas ni en el
    pliegue y con todas las elegidas dentro."""
    chapters, crops, pcfg = _real_chapters(real_cache)
    spec = spec_from_config(ACFG, 4 + 2 * sum(1 + b for _, b in chapters))
    page = 4
    t0 = time.perf_counter()
    plans = []
    for photos, b in chapters:
        page += 2
        plans.append(paginate(photos, b, page, spec, crops, pcfg))
        page += 2 * b
    elapsed = time.perf_counter() - t0
    assert elapsed < 6, f"{elapsed:.2f} s"  # ≈0,7 s en un M2
    for (_, b), plan in zip(chapters, plans):
        assert len(plan.spreads) == b
        assert not plan.skipped
        for sp in plan.spreads:
            for pp in sp.page_plans:
                for pl in pp.placements:
                    assert pl.crop.faces_cut == 0 and pl.crop.faces_in_band == 0, pl.photo
                    assert pl.dpi >= spec.dpi_min, pl.photo
