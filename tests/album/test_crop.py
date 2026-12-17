import numpy as np
import pytest
from support.crops import CFG, eyes_visible, holds, inside, min_air, need_box, overlap_x, px_aspect, sal_grid

from resumen.album.crop.faces import significant_faces
from resumen.album.crop.settings import DEFAULTS, config
from resumen.album.crop.solve import best_crop, full_frame
from resumen.album.crop.window import Crop, effective_dpi

# --- caras importantes ----------------------------------------------------------


def test_significant_faces_ignore_tiny_background_faces():
    big = [0.40, 0.30, 0.20, 0.20, 0.95]  # 4 % del área
    medium = [0.10, 0.40, 0.08, 0.08, 0.93]  # 0,64 %: 16 % de la mayor → cuenta
    background = [0.80, 0.50, 0.03, 0.03, 0.90]  # 0,09 %: turista del fondo
    assert significant_faces([big, medium, background], CFG) == [big, medium]
    # todas diminutas: ninguna manda (paisaje con gente lejos)
    assert significant_faces([background, [0.1, 0.1, 0.02, 0.02, 0.9]], CFG) == []
    assert significant_faces([], CFG) == [] and significant_faces(None, CFG) == []


def test_significant_faces_group_keeps_everyone_and_respects_score():
    group = [[0.1 + 0.2 * i, 0.4, 0.07, 0.09, 0.95] for i in range(4)]
    assert significant_faces(group, CFG) == group
    # una «cara» enorme y dudosa (un cartel) deja al grupo como secundario por defecto (YuNet ya
    # filtra al analizar); `face_min_score` sirve para descartarla y que vuelva a mandar el grupo
    poster = [0.5, 0.05, 0.3, 0.3, 0.8]
    assert significant_faces(group + [poster], CFG) == [poster]
    assert significant_faces(group + [poster], {**CFG, "face_min_score": 0.92}) == group


def test_significant_faces_clip_boxes_outside_the_image():
    # el detector se sale del borde: el área se mide dentro de la foto
    assert significant_faces([[0.95, 0.5, 0.2, 0.2, 0.9], [0.3, 0.3, 0.1, 0.1, 0.9]], CFG) == [
        [0.95, 0.5, 0.2, 0.2, 0.9],
        [0.3, 0.3, 0.1, 0.1, 0.9],
    ]
    # casi toda fuera: dentro quedan 0,005 × 0,2 = 0,1 % de la foto, por debajo de los mínimos
    assert significant_faces([[0.995, 0.5, 0.2, 0.2, 0.9], [0.3, 0.3, 0.1, 0.1, 0.9]], CFG) == [
        [0.3, 0.3, 0.1, 0.1, 0.9]
    ]


def test_significant_faces_ignore_small_faces_cut_by_the_frame():
    subject = [0.40, 0.40, 0.12, 0.12, 0.94]  # 1,44 %: la protagonista
    passerby = [0.0, 0.56, 0.054, 0.051, 0.80]  # 0,28 % pegada al borde izquierdo (caso real)
    assert significant_faces([subject, passerby], CFG) == [subject]
    # la misma cara separada del borde sí cuenta: es alguien del grupo
    neighbour = [0.05, 0.56, 0.054, 0.051, 0.80]
    assert significant_faces([subject, neighbour], CFG) == [subject, neighbour]
    # una cara grande que toca el borde (quien sujeta el móvil en un selfie) cuenta
    selfie = [0.70, 0.30, 0.30, 0.32, 0.88]
    assert significant_faces([subject, selfie], CFG) == [subject, selfie]
    # asomando por abajo, recortada por el encuadre: no manda aunque sea la única
    tourist = [0.188, 0.967, 0.04, 0.037, 0.75]
    assert significant_faces([tourist], CFG) == []
    assert significant_faces([tourist], {**CFG, "face_edge_area": 0.0}) == [tourist]
    # con eso, el recorte de un monumento no baja a buscar al turista del borde
    c = best_crop(4284, 5712, [tourist], None, 2.0, cfg=CFG)
    assert c.rect[1] == pytest.approx(CFG["center_y"] * (1 - c.rect[3]))


# --- geometría -----------------------------------------------------------------------


def test_kept_is_exact_for_43_in_square():
    c = best_crop(4000, 3000, [], None, 1.0, cfg=CFG)
    assert c.kept == pytest.approx(0.75)
    assert c.rect == pytest.approx((0.125, 0.0, 0.75, 1.0))  # centrada
    assert px_aspect(c, 4000, 3000) == pytest.approx(1.0)
    assert c.saliency_kept == 1.0 and c.faces_cut == 0 and c.faces_in_band == 0
    assert c.cost == pytest.approx(CFG["w_loss"] * 0.25)


def test_same_aspect_keeps_the_whole_photo():
    c = best_crop(4032, 3024, [[0.4, 0.3, 0.1, 0.13, 0.9]], sal_grid(0, 0, 0.3, 0.3), 4032 / 3024, cfg=CFG)
    assert c.rect == (0.0, 0.0, 1.0, 1.0) and c.kept == 1.0 and c.saliency_kept == pytest.approx(1.0)
    assert c.faces_cut == 0 and c.cost == pytest.approx(0.0, abs=1e-9)


def test_no_faces_no_saliency_vertical_sits_a_bit_above_center():
    c = best_crop(3000, 4000, None, None, 1.0, cfg=CFG)
    x, y, w, h = c.rect
    assert (x, w) == (0.0, 1.0) and h == pytest.approx(0.75)
    assert 0.0 < y < (1 - h) / 2  # algo por encima del centro
    assert y == pytest.approx(CFG["center_y"] * (1 - h))


@pytest.mark.parametrize(
    "img,aspect,kept",
    [
        ((4032, 3024), 3.0, (4 / 3) / 3),
        ((9564, 3854), 1.0, 3854 / 9564),
        ((3024, 4032), 2.0, 0.375),
        ((4032, 3024), 0.75, 0.5625),
    ],
)
def test_extreme_aspects_take_the_largest_window(img, aspect, kept):
    c = best_crop(*img, [], None, aspect, cfg=CFG)
    assert c.kept == pytest.approx(kept)
    assert px_aspect(c, *img) == pytest.approx(aspect)
    assert max(c.rect[2], c.rect[3]) == pytest.approx(1.0)


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        best_crop(4000, 3000, [], None, 0.0, cfg=CFG)
    with pytest.raises(ValueError):
        best_crop(0, 3000, [], None, 1.0, cfg=CFG)
    with pytest.raises(ValueError):
        effective_dpi((0, 0, 1, 1), 4000, 3000, 0, 100)


# --- caras -----------------------------------------------------------------------------


def test_vertical_photo_in_horizontal_slot_keeps_the_face_with_air():
    face = [0.40, 0.12, 0.20, 0.13, 0.95]  # retrato: cara arriba
    sal = sal_grid(0.0, 0.7, 1.0, 1.0)  # lo «interesante» abajo (suelo con textura)
    c = best_crop(3000, 4000, [face], sal, 1.5, cfg=CFG)
    mx, my = min_air(face, 3000, 4000)
    assert c.faces_cut == 0 and inside(face, c.rect, mx, my)
    assert c.rect[3] == pytest.approx(0.5)


def test_portrait_keeps_hair_above_and_shoulders_below_when_it_fits():
    face = [0.42, 0.30, 0.16, 0.12, 0.95]
    c = best_crop(3000, 4000, [face], None, 1.5, cfg=CFG)
    side = max(face[2] * 3000, face[3] * 4000)
    top, bottom = CFG["face_air_top"] * side / 4000, CFG["face_air_bottom"] * side / 4000
    _, y, _, h = c.rect
    assert y <= face[1] - top + 1e-9 and y + h >= face[1] + face[3] + bottom - 1e-9


def test_horizontal_photo_in_vertical_slot_keeps_off_center_face():
    face = [0.05, 0.35, 0.10, 0.14, 0.95]  # persona a la izquierda
    sal = sal_grid(0.6, 0.0, 1.0, 1.0)  # y textura a la derecha: manda la cara
    c = best_crop(4000, 3000, [face], sal, 0.75, cfg=CFG)
    assert c.faces_cut == 0 and inside(face, c.rect, *min_air(face, 4000, 3000))


def test_horizontal_photo_in_vertical_slot_follows_saliency():
    sal = sal_grid(0.70, 0.2, 0.95, 0.8, floor=0.002)
    c = best_crop(4000, 3000, [], sal, 0.75, cfg=CFG)
    x, _, w, _ = c.rect
    assert x + w >= 0.95 - 1e-9 and x <= 0.70  # el sujeto entero dentro
    assert c.saliency_kept > 0.9
    left = best_crop(4000, 3000, [], sal_grid(0.05, 0.2, 0.3, 0.8, floor=0.002), 0.75, cfg=CFG)
    assert left.rect[0] == pytest.approx(0.0)


def test_group_photo_keeps_everyone_when_it_fits():
    faces = [[0.30 + 0.09 * i, 0.40, 0.06, 0.08, 0.9] for i in range(4)]
    c = best_crop(4032, 3024, faces, None, 1.0, cfg=CFG)
    assert c.faces_cut == 0
    assert all(inside(f, c.rect, *min_air(f, 4032, 3024)) for f in faces)


def test_impossible_faces_are_reported_and_never_sliced():
    # dos personas en los extremos de una panorámica, hueco vertical: no caben las dos
    a, b = [0.05, 0.4, 0.06, 0.15, 0.9], [0.88, 0.4, 0.06, 0.15, 0.9]
    c = best_crop(9000, 3000, [a, b], None, 0.75, cfg=CFG)
    assert c.faces_cut == 1 and c.cost > CFG["w_face"]
    # una entera y la otra fuera del todo (ni media cara, ni una oreja en el borde)
    kept = [f for f in (a, b) if inside(f, c.rect)]
    assert len(kept) == 1
    other = b if kept[0] is a else a
    assert overlap_x(other, c.rect) == 0.0
    side = max(other[2] * 9000, other[3] * 3000)
    gap = CFG["face_air"] * side / 9000
    x, _, w, _ = c.rect
    assert other[0] >= x + w + gap - 1e-9 or other[0] + other[2] <= x - gap + 1e-9
    # la que se queda es la mayor
    big = [0.05, 0.4, 0.08, 0.2, 0.9]
    c2 = best_crop(9000, 3000, [big, b], None, 0.75, cfg=CFG)
    assert inside(big, c2.rect) and overlap_x(b, c2.rect) == 0.0


def test_face_larger_than_the_window_is_cut_through_the_eyes():
    face = [0.30, 0.10, 0.45, 0.55, 0.95]  # selfie muy cerca, hueco muy apaisado
    c = best_crop(3000, 4000, [face], None, 3.0, cfg=CFG)
    assert c.faces_cut == 1 and c.cost > CFG["w_face"] * 0.5
    # no puede caber: se queda con los ojos (ni la barbilla sola, ni el pecho sin cara)
    assert eyes_visible(face, c.rect) == pytest.approx(1.0)


def test_people_photo_never_loses_everybody():
    # selfie de dos (vertical) en una panorámica a doble página: no caben con aire y la franja
    # del pliegue cae entre ellos. Antes salían dos torsos sin cabeza; ahora se ven los ojos.
    a, b = [0.30, 0.32, 0.27, 0.25, 0.92], [0.53, 0.19, 0.37, 0.36, 0.91]
    c = best_crop(2316, 3088, [a, b], None, 2.07, band=(0.452, 0.548), cfg=CFG)
    assert c.faces_cut >= 1
    assert max(eyes_visible(a, c.rect), eyes_visible(b, c.rect)) >= 0.5
    # retrato en una tira 3:1 con el pliegue encima de la cara: mejor partida que fuera
    face = [0.36, 0.23, 0.27, 0.31, 0.93]
    c = best_crop(4284, 5712, [face], None, 3.0, band=(0.45, 0.55), cfg=CFG)
    assert eyes_visible(face, c.rect) >= 0.5


def test_full_body_person_keeps_the_feet_when_they_fit():
    face = [0.48, 0.30, 0.045, 0.034, 0.9]  # persona de cuerpo entero, pequeña
    feet = face[1] + face[3] * (1 + CFG["body_height"])
    c = best_crop(3000, 4000, [face], None, 1.5, cfg=CFG)
    assert c.faces_cut == 0 and c.rect[1] + c.rect[3] >= feet - 1e-6
    assert inside(face, c.rect, *min_air(face, 3000, 4000))
    # solo con la cara en su altura preferida se le cortaban las piernas
    no_body = best_crop(3000, 4000, [face], None, 1.5, cfg={**CFG, "w_body": 0.0})
    assert no_body.rect[1] + no_body.rect[3] < feet - 0.02


def test_soft_terms_do_not_grow_with_the_number_of_faces():
    # aire y cuerpo son medias ponderadas: duplicar la cara no cambia nada (un grupo no pesa
    # más que un retrato al comparar huecos)
    face = [0.42, 0.30, 0.16, 0.12, 0.95]
    one = best_crop(3000, 4000, [face], None, 1.5, cfg=CFG)
    two = best_crop(3000, 4000, [face, list(face)], None, 1.5, cfg=CFG)
    assert one.cost > CFG["w_loss"] * (1 - one.kept) + 0.01  # hay términos suaves en juego
    assert two.rect == pytest.approx(one.rect) and two.cost == pytest.approx(one.cost)


def test_face_cut_in_the_original_does_not_penalize():
    # cara pegada al borde superior de la foto: no se le exige aire que no existe
    face = [0.40, 0.0, 0.2, 0.12, 0.9]
    c = best_crop(3000, 4000, [face], None, 1.0, cfg=CFG)
    assert c.faces_cut == 0 and c.rect[1] == pytest.approx(0.0)


def test_cost_grows_with_the_loss_and_with_cut_faces():
    faces = [[0.45, 0.3, 0.1, 0.13, 0.9]]
    costs = [best_crop(4032, 3024, faces, None, a, cfg=CFG).cost for a in (4 / 3, 1.0, 0.75, 0.5)]
    assert costs == sorted(costs) and costs[0] == pytest.approx(0.0, abs=1e-9)
    ok = best_crop(4032, 3024, faces, None, 0.75, cfg=CFG)
    bad = best_crop(4032, 3024, [[0.1, 0.3, 0.1, 0.13, 0.9], [0.8, 0.3, 0.1, 0.13, 0.9]], None, 0.75, cfg=CFG)
    assert bad.faces_cut == 1 and bad.cost > ok.cost + CFG["w_face"]


# --- pliegue ---------------------------------------------------------------------------------


def test_fold_band_is_avoided_when_possible():
    face = [0.46, 0.35, 0.08, 0.11, 0.95]  # cara en el centro de una foto 4:3
    band = (0.46, 0.54)  # hueco cuadrado partido por el lomo
    c = best_crop(4032, 3024, [face], None, 1.0, band=band, cfg=CFG)
    assert c.faces_in_band == 0 and c.faces_cut == 0
    x, _, w, _ = c.rect
    bx0, bx1 = x + band[0] * w, x + band[1] * w
    assert face[0] + face[2] <= bx0 + 1e-9 or face[0] >= bx1 - 1e-9
    free = best_crop(4032, 3024, [face], None, 1.0, cfg=CFG)
    assert free.rect != c.rect and c.cost >= free.cost


def test_fold_band_unavoidable_is_reported():
    face = [0.46, 0.35, 0.08, 0.11, 0.95]
    c = best_crop(4032, 3024, [face], None, 4032 / 3024, band=(0.45, 0.55), cfg=CFG)
    assert c.faces_in_band == 1 and c.cost >= CFG["w_band"] * 0.5
    # sin caras el pliegue da igual
    assert best_crop(4032, 3024, [], None, 1.0, band=(0.45, 0.55), cfg=CFG).faces_in_band == 0
    # cara fuera de la franja: nada
    assert (
        best_crop(4032, 3024, [[0.1, 0.3, 0.1, 0.13, 0.9]], None, 4032 / 3024, band=(0.0, 0.05), cfg=CFG).faces_in_band
        == 0
    )


def test_zoom_can_free_a_face_from_the_fold():
    face = [0.46, 0.35, 0.08, 0.11, 0.95]
    cfg = {**CFG, "max_zoom": 1.25}
    c = best_crop(4032, 3024, [face], None, 4032 / 3024, band=(0.45, 0.55), cfg=cfg)
    assert c.faces_in_band == 0 and c.faces_cut == 0 and 0.6 < c.kept < 1.0
    assert px_aspect(c, 4032, 3024) == pytest.approx(4032 / 3024)
    # sin motivo no amplía aunque se le permita
    assert best_crop(4032, 3024, [face], None, 1.0, cfg=cfg).kept == pytest.approx(0.75)


def test_full_frame_for_contain():
    c = full_frame(4032, 3024)
    assert c == Crop(rect=(0.0, 0.0, 1.0, 1.0), kept=1.0, saliency_kept=1.0, faces_cut=0, faces_in_band=0, cost=0.0)
    hit = full_frame(4032, 3024, [[0.0, 0.3, 0.1, 0.13, 0.9]], band=(0.0, 0.05), cfg=CFG)
    assert hit.rect == (0.0, 0.0, 1.0, 1.0) and hit.faces_in_band == 1 and hit.cost > 0


# --- zona segura (huecos a sangre) -------------------------------------------------------------


def test_faces_stay_inside_the_safe_zone_of_a_bleed_slot():
    face = [0.70, 0.35, 0.08, 0.11, 0.95]
    sal = sal_grid(0.0, 0.0, 0.3, 1.0, floor=0.001)  # la saliencia tira hacia la izquierda
    safe = (0.06, 0.06, 0.88, 0.88)
    free = best_crop(4032, 3024, [face], sal, 1.0, cfg=CFG)
    guarded = best_crop(4032, 3024, [face], sal, 1.0, safe=safe, cfg=CFG)

    def safe_rect(c):
        x, y, w, h = c.rect
        return (x + safe[0] * w, y + safe[1] * h, safe[2] * w, safe[3] * h)

    box = need_box(face, 4032, 3024)
    assert guarded.faces_cut == 0 and holds(box, safe_rect(guarded))
    assert not holds(box, safe_rect(free))  # sin zona segura la cara iría al borde
    assert guarded.rect[0] > free.rect[0]


def test_face_that_cannot_leave_the_trim_is_reported():
    face = [0.01, 0.4, 0.08, 0.1, 0.95]  # pegada al borde en una foto del aspecto del hueco
    safe = (0.05, 0.05, 0.9, 0.9)
    assert best_crop(4032, 3024, [face], None, 4032 / 3024, cfg=CFG).faces_cut == 0
    assert best_crop(4032, 3024, [face], None, 4032 / 3024, safe=safe, cfg=CFG).faces_cut == 1
    ff = full_frame(4032, 3024, [face], safe=safe, cfg=CFG)
    assert ff.rect == (0.0, 0.0, 1.0, 1.0) and ff.faces_cut == 1 and ff.cost > CFG["w_face"] * 0.5
    with pytest.raises(ValueError):
        best_crop(4032, 3024, [face], None, 1.0, safe=(0.5, 0.5, 0.0, 0.2), cfg=CFG)


# --- ppp ------------------------------------------------------------------------------------


def test_effective_dpi_takes_the_worst_axis():
    assert effective_dpi((0, 0, 1, 1), 4032, 3024, 254, 190.5) == pytest.approx(403.2)
    # recorte a la mitad de ancho: 2016 px en 100 mm → 512 ppp; alto 3024 px en 100 mm → 768
    assert effective_dpi((0.25, 0, 0.5, 1), 4032, 3024, 100, 100) == pytest.approx(512.064)
    c = best_crop(4032, 3024, [], None, 1.0, cfg=CFG)
    # 30 cm a sangre: 3024 px / (306 mm / 25,4) ≈ 251 ppp
    assert effective_dpi(c.rect, 4032, 3024, 306, 306) == pytest.approx(3024 * 25.4 / 306)


# --- determinismo y caché ---------------------------------------------------------------------------


def test_deterministic():
    faces = [[0.2, 0.3, 0.1, 0.13, 0.9], [0.5, 0.35, 0.09, 0.12, 0.85]]
    sal = sal_grid(0.1, 0.2, 0.7, 0.9, floor=0.001)
    runs = {best_crop(4032, 3024, faces, sal, a, band=(0.4, 0.5), cfg=CFG) for a in [0.75] * 5}
    assert len(runs) == 1


def test_accepts_numpy_inputs():
    # caras y rejilla como arrays de numpy (no solo listas del JSON): mismo resultado
    faces = [[0.2, 0.3, 0.1, 0.13, 0.9], [0.5, 0.35, 0.09, 0.12, 0.85]]
    sal = sal_grid(0.1, 0.2, 0.7, 0.9, floor=0.001)
    ref = best_crop(4032, 3024, faces, sal, 0.75, band=(0.4, 0.5), cfg=CFG)
    alt = best_crop(4032, 3024, np.array(faces), {"grid": np.array(sal["grid"])}, 0.75, band=(0.4, 0.5), cfg=CFG)
    assert alt == ref
    assert significant_faces(np.zeros((0, 5)), CFG) == []
    assert best_crop(4032, 3024, None, {"grid": []}, 1.0, cfg=CFG) == best_crop(4032, 3024, None, None, 1.0, cfg=CFG)


def test_config_merges_defaults():
    assert config()["w_face"] == DEFAULTS["w_face"]
    assert config({"w_face": 3})["w_face"] == 3 and config({"w_face": 3})["w_band"] == DEFAULTS["w_band"]
