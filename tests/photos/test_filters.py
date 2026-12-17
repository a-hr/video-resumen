"""Filtros duros: cada foto, por qué se descarta."""

from resumen.photos.select.filters import hard_filters


def _asset(i, camera="Marca Modelo", undated=False):
    return {
        "id": i,
        "camera": camera,
        "format": "HEIC",
        "width": 3024,
        "height": 4032,
        "from_app": False,
        "undated": undated,
        "software": None,
    }


def _feats(junk=0.0, accidental=0.0, faces=(), blur=0.2):
    return {
        "quality": {"blur_crete_best": blur, "brightness": 0.5, "dark_frac": 0.0, "bright_frac": 0.0},
        "clip": {"junk_prob": junk, "junk_top": "a photo of a restaurant menu", "accidental_prob": accidental},
        "faces": [list(f) for f in faces],
    }


FCFG = {
    "filters": {
        "blur": {"percentile": 10, "min_excess": 0.10},
        "exposure": {"dark_brightness": 0.1, "dark_fraction": 0.7, "bright_fraction": 0.4, "bright_brightness": 0.88},
        "junk": {
            "clip_threshold": 0.6,
            "combined_clip": 0.3,
            "heuristic_threshold": 0.5,
            "face_area_veto": 0.008,
            "heuristics": {"no_camera": 0.4, "png": 0.3, "screen_ratio": 0.2, "from_app": 0.3, "undated": 0.1},
        },
        "accidental_threshold": 0.9,
        "exclude_undated": True,
    }
}


def codes(out, i):
    return [r["code"] for r in out[i]]


def test_menu_without_people_is_junk_but_person_in_front_of_menu_is_not():
    assets = [_asset("menu"), _asset("persona")]
    feats = {"menu": _feats(junk=0.85), "persona": _feats(junk=0.85, faces=[(0.4, 0.2, 0.15, 0.12, 0.9)])}
    out = hard_filters(assets, feats, FCFG)
    assert codes(out, "menu") == ["junk"]
    assert codes(out, "persona") == []


def test_screenshot_heuristics_combine_with_clip():
    assets = [_asset("captura", camera=None, undated=True)]
    out = hard_filters(assets, {"captura": _feats(junk=0.35, faces=[(0.4, 0.2, 0.15, 0.12, 0.9)])}, FCFG)
    assert "junk" in codes(out, "captura") and "undated" in codes(out, "captura")


def test_accidental_requires_no_faces():
    assets = [_asset("hombro"), _asset("selfie")]
    feats = {"hombro": _feats(accidental=0.99), "selfie": _feats(accidental=0.99, faces=[(0.3, 0.3, 0.3, 0.3, 0.9)])}
    out = hard_filters(assets, feats, FCFG)
    assert codes(out, "hombro") == ["accidental"]
    assert codes(out, "selfie") == []


def test_blur_threshold_is_relative_to_the_folder():
    # Carpeta nítida: la «peor» no se descarta si no se aleja de la mediana
    assets = [_asset(f"F{i}") for i in range(10)]
    feats = {f"F{i}": _feats(blur=0.18 + 0.005 * i) for i in range(10)}
    assert all(not v for v in hard_filters(assets, feats, FCFG).values())
    # Una claramente borrosa sí
    feats["F9"] = _feats(blur=0.45)
    out = hard_filters(assets, feats, FCFG)
    assert codes(out, "F9") == ["blur"] and sum(bool(v) for v in out.values()) == 1
