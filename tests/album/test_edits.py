"""Ediciones del álbum: operaciones sobre el documento (lógica pura, sin maquetar de verdad)."""

import pytest
from pydantic import TypeAdapter, ValidationError

from resumen.album.edits.apply import EditError, apply_op
from resumen.album.edits.document import Edits, HeldSpread
from resumen.album.edits.operations import Op
from resumen.album.edits.snapshot import freeze, home_scenes
from resumen.album.story.manual import manual_selection, manual_spreads, text_for

OPS = TypeAdapter(list[Op])

# Dos capítulos: 0 con fotos a0…a9 (dos escenas) y 1 con b0…b5. «x» está descartada (cerca de a3),
# «z» no tiene fecha.
A = [f"a{i}" for i in range(10)]
B = [f"b{i}" for i in range(6)]


def make_story(aspects=None):
    ts = {**{i: 100.0 + k for k, i in enumerate(A)}, **{i: 500.0 + k for k, i in enumerate(B)}, "x": 103.4, "z": 9999.0}
    reasons = {"x": [{"code": "blur"}], "z": [{"code": "undated"}]}
    scene = lambda sid, ids: {"id": sid, "members": ids, "selected": []}  # noqa: E731
    return {
        "chapters": [{"scenes": [scene("1.1", A[:5]), scene("1.2", A[5:])]}, {"scenes": [scene("2.1", B)]}],
        "items": [
            {
                "id": i,
                "ts": t,
                "aspect": (aspects or {}).get(i, 0.75),
                "status": "discarded" if i in reasons else "candidate",
                "reasons": reasons.get(i, []),
            }
            for i, t in ts.items()
        ],
    }


def photo(i, page, role="body"):
    return {"type": "photo", "photo_id": i, "pages": [page], "role": role}


def make_album():
    """Portada a9, héroes a0 y b0, cierre b5; cuerpos [a1 a2 | a3], [a4 | a5] y [b1 | b2 b3]."""

    def body(index, page, chapter, left, right, templates):
        return {
            "index": index,
            "kind": "body",
            "pages": [page, page + 1],
            "chapter": chapter,
            "templates": templates,
            "elements": [photo(i, page) for i in left] + [{"type": "text"}] + [photo(i, page + 1) for i in right],
        }

    def single(index, kind, page, i, role, chapter=None):
        return {
            "index": index,
            "kind": kind,
            "pages": [page - 1, page],
            "chapter": chapter,
            "templates": ["t", "p"],
            "elements": [photo(i, page, role)],
        }

    return {
        "pages": 14,
        "spreads": [
            single(1, "front", 3, "a9", "cover"),
            single(2, "opening", 5, "a0", "hero", "A"),
            body(3, 6, "A", ["a1", "a2"], ["a3"], ["p2", "p1"]),
            body(4, 8, "A", ["a4"], ["a5"], ["p1", "p1"]),
            single(5, "opening", 11, "b0", "hero", "B"),
            body(6, 12, "B", ["b1"], ["b2", "b3"], ["p1", "p2"]),
            single(7, "closing", 14, "b5", "closer"),
        ],
    }


def best(ids):
    """Maqueta de mentira: todas las fotos en la página izquierda; una sola o más de 12 no caben."""
    return HeldSpread(templates=["auto", "auto"], pages=[list(ids), []]) if 2 <= len(ids) <= 12 else None


def run(*ops, ed=None, story=None, **kw):
    ed = ed or Edits()
    for op in OPS.validate_python(list(ops)):
        ed = apply_op(ed, op, story or make_story(), make_album(), best, **kw)
    return ed


def spreads(ed):
    return [h.ids for h in ed.spreads]


START = [["a1", "a2", "a3"], ["a4", "a5"], ["b1", "b2", "b3"]]


def test_first_edit_freezes_the_book_as_seen():
    ed = run({"op": "lock", "spread": 3, "value": True})
    assert set(ed.selection) == {"a9", "a0", "a1", "a2", "a3", "a4", "a5", "b0", "b1", "b2", "b3", "b5"}
    assert (ed.roles.cover, ed.roles.closer, ed.roles.heroes) == ("a9", "b5", ["a0", "b0"])
    assert spreads(ed) == START and [h.pinned for h in ed.spreads] == [True, False, False]
    assert ed.spreads[0].pages == [["a1", "a2"], ["a3"]] and ed.spreads[0].anchor == 102.0


def test_the_original_document_is_never_touched():
    before = run({"op": "lock", "spread": 3, "value": True})
    copy = before.model_copy(deep=True)
    run({"op": "remove", "id": "a1"}, ed=before)
    assert before == copy


def test_removing_a_photo_only_recomposes_its_spread():
    ed = run({"op": "remove", "id": "a2"})
    assert spreads(ed) == [["a1", "a3"], *START[1:]] and "a2" not in ed.selection
    assert ed.spreads[0].templates == ["auto", "auto"] and ed.spreads[0].anchor == 102.0


def test_a_spread_left_with_one_photo_joins_its_neighbour():
    ed = run({"op": "remove", "id": "a4"})
    assert spreads(ed) == [["a1", "a2", "a3", "a5"], START[2]]


def test_adding_a_photo_goes_to_the_spread_nearest_in_time():
    ed = run({"op": "include", "ids": ["a6"], "value": True})
    assert spreads(ed) == [START[0], ["a4", "a5", "a6"], START[2]]
    ed = run({"op": "include", "ids": ["x"], "value": True})  # una descartada, por su hora
    assert spreads(ed) == [["a1", "a2", "a3", "x"], *START[1:]]


def test_a_spread_that_would_overflow_is_released_for_the_layout_to_split():
    ed = run({"op": "include", "ids": ["a6", "a7", "a8"], "value": True}, roomy=4)
    assert spreads(ed) == [START[0], START[2]] and {"a4", "a5", "a6", "a7", "a8"} <= set(ed.selection)


def test_pinned_spreads_do_not_receive_photos():
    ed = run({"op": "lock", "spread": 4, "value": True}, {"op": "include", "ids": ["a6"], "value": True})
    assert spreads(ed) == [["a1", "a2", "a3", "a6"], *START[1:]]


def test_replace_from_outside_keeps_the_layout_when_the_shape_matches():
    ed = run({"op": "replace", "old": "a2", "new": "a7"})
    assert ed.spreads[0].pages == [["a1", "a7"], ["a3"]] and ed.spreads[0].templates == ["p2", "p1"]
    assert "a2" not in ed.selection and "a7" in ed.selection
    ed = run({"op": "replace", "old": "a2", "new": "a7"}, story=make_story({"a7": 1.33}))
    assert ed.spreads[0].templates == ["auto", "auto"] and set(ed.spreads[0].ids) == {"a1", "a7", "a3"}


def test_replace_inside_the_book_swaps_both():
    ed = run({"op": "replace", "old": "a1", "new": "a3"})  # mismo pliego: huecos cambiados
    assert ed.spreads[0].pages == [["a3", "a2"], ["a1"]] and ed.spreads[0].templates == ["p2", "p1"]
    ed = run({"op": "replace", "old": "a1", "new": "a5"})  # entre pliegos
    assert spreads(ed) == [["a5", "a2", "a3"], ["a4", "a1"], START[2]]
    ed = run({"op": "replace", "old": "a0", "new": "a5"})  # apertura ↔ cuerpo
    assert ed.roles.heroes == ["b0", "a5"] and spreads(ed)[1] == ["a4", "a0"]
    ed = run({"op": "replace", "old": "a9", "new": "a0"})  # portada ↔ apertura
    assert ed.roles.cover == "a0" and sorted(ed.roles.heroes) == ["a9", "b0"] and spreads(ed) == START


def test_replace_across_chapters_only_for_the_cover():
    with pytest.raises(EditError, match="mismo capítulo"):
        run({"op": "replace", "old": "a1", "new": "b4"})
    ed = run({"op": "replace", "old": "a9", "new": "b1"})
    assert ed.roles.cover == "b1" and spreads(ed)[2] == ["b2", "b3"]
    assert any("a9" in h.ids for h in ed.spreads[:2]), "la portada anterior vuelve a su capítulo"


def test_new_roles_keep_the_old_photo_in_the_book():
    ed = run({"op": "role", "role": "hero", "id": "a7"})
    assert ed.roles.heroes == ["b0", "a7"] and "a0" in spreads(ed)[0]
    ed = run({"op": "role", "role": "closer", "id": "b2"})  # mismo capítulo: se cambian el sitio
    assert ed.roles.closer == "b2" and spreads(ed)[2] == ["b1", "b5", "b3"]
    with pytest.raises(EditError, match="capítulo"):
        run({"op": "role", "role": "cover", "id": "z"})


def test_add_to_a_spread_moves_the_photo():
    ed = run({"op": "add", "spread": 3, "id": "a5"}, {"op": "add", "spread": 3, "id": "a8"})
    assert {"a1", "a2", "a3", "a5", "a8", "a4"} == set(ed.spreads[0].ids)  # a4, sola, se une también
    with pytest.raises(EditError, match="otro capítulo"):
        run({"op": "add", "spread": 3, "id": "b4"})


def test_arrange_needs_the_same_photos():
    layout = {"templates": ["q1", "q2"], "pages": [["a3"], ["a1", "a2"]]}
    ed = run({"op": "arrange", "spread": 3, "layout": layout})
    assert ed.spreads[0].templates == ["q1", "q2"] and ed.spreads[0].pages == [["a3"], ["a1", "a2"]]
    with pytest.raises(EditError, match="ha cambiado"):
        run({"op": "arrange", "spread": 4, "layout": layout})
    with pytest.raises(EditError, match="no se puede"):
        run({"op": "lock", "spread": 2, "value": True})  # una apertura no es un pliego de cuerpo


def test_relayout_and_pages_only_keep_pinned_spreads():
    ed = run({"op": "lock", "spread": 4, "value": True}, {"op": "relayout"})
    assert spreads(ed) == [["a4", "a5"]] and len(ed.selection) == 12
    assert ed.pages == 14, "recolocar no cambia las páginas del libro"
    ed = run({"op": "pages", "value": 40})
    assert ed.pages == 40 and ed.selection is None  # sin tocar fotos sigue en automático


def test_texts_crops_and_reset():
    ed = run(
        {"op": "text", "key": "title", "value": "  Nuestro   viaje "},
        {"op": "text", "key": "caption:a1", "value": ""},
        {"op": "text", "key": "chapter:a0", "value": ""},
        {"op": "crop", "id": "a1", "crop": {"x": 0.2, "y": 0.3, "zoom": 2}},
    )
    assert ed.texts == {"title": "Nuestro viaje", "caption:a1": ""} and ed.selection is None
    assert ed.crops["a1"].zoom == 2
    ed = run({"op": "text", "key": "title", "value": None}, {"op": "crop", "id": "a1", "crop": None}, ed=ed)
    assert "title" not in ed.texts and not ed.crops
    ed = run({"op": "remove", "id": "a1"}, {"op": "reset", "what": "selection"}, ed=ed)
    assert ed.selection is None and not ed.spreads and ed.texts == {"caption:a1": ""}
    assert run({"op": "reset"}, ed=ed).is_empty()


def test_invalid_operations_are_rejected():
    for bad in (
        {"op": "text", "key": "otro", "value": "x"},
        {"op": "crop", "id": "a1", "crop": {"zoom": 0.5}},
        {"op": "volar"},
        {"op": "include", "ids": [], "value": True},
    ):
        with pytest.raises(ValidationError):
            OPS.validate_python([bad])
    with pytest.raises(EditError, match="No existe"):
        run({"op": "include", "ids": ["nope"], "value": True})
    with pytest.raises(EditError, match="sin ninguna foto"):
        run({"op": "include", "ids": [*A, *B], "value": False})


def test_sync_keeps_the_order_of_the_book_even_with_photos_of_another_moment():
    """El segundo pliego lleva fotos anteriores a las del primero: sus momentos siguen creciendo."""
    album = make_album()
    album["spreads"][2]["elements"] = [photo("a7", 6), photo("a8", 7)]
    ed = Edits()
    freeze(ed, make_story(), album)
    assert ed.spreads[0].anchor == 107.0 and ed.spreads[1].anchor > 107.0


def test_discarded_photos_have_a_home():
    home = home_scenes(make_story())
    assert home["x"] == (0, "1.1") and home["z"] == (None, None) and home["b2"] == (1, "2.1")


def test_manual_selection_and_page_growth():
    assert manual_selection(Edits()) is None
    ed = Edits(selection=["a", "b"], photos={"c": "pinned", "b": "excluded"})
    assert manual_selection(ed) == ["a", "c"]
    # 4 pliegos de reparto: 10 fotos caben; 60 piden 9 + apertura; sin fotos, ninguno
    assert manual_spreads([4, 4, 4], [10, 60, -1], [(0, 0)] * 3, 3.5) == [4, 10, 0]
    assert manual_spreads([2], [12], [(2, 5)], 3.5) == [4]  # 2 fijados + 1 para el resto + apertura
    assert text_for({"scene:b": "Barrio"}, "scene", ["a", "b"]) == "Barrio"
    assert text_for({"scene:b": ""}, "scene", ["a", "b"]) == "" and text_for({}, "scene", ["a"]) is None


# --- estilo y fotogramas --------------------------------------------------------------------


def test_style_survives_starting_over():
    ed = run({"op": "style", "value": "minimal"}, {"op": "remove", "id": "a2"}, {"op": "reset", "what": "all"})
    assert ed == Edits(style="minimal") and ed.is_empty()


def test_sequence_does_not_fix_the_book_but_a_frame_does():
    crop = {"op": "crop", "id": "a1", "crop": {"x": 0.5, "y": 0.5, "zoom": 1.2}}
    ed = run(crop, {"op": "frames", "id": "a1", "times": [2, 0.5, 1, 1.5]})
    assert ed.frames == {"a1": [0.5, 1, 1.5, 2]} and ed.selection is None and not ed.crops
    ed = run({"op": "frames", "id": "a1", "times": [0.7]}, ed=ed)
    assert ed.frames == {"a1": [0.7]} and ed.selection is not None
    assert run({"op": "frames", "id": "a1", "times": None}, ed=ed).frames == {}


def test_frames_are_one_or_four():
    with pytest.raises(ValidationError):
        run({"op": "frames", "id": "a1", "times": [1, 2]})
