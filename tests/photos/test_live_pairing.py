from pathlib import Path

from resumen.photos.ingest.scan import pair_live_photos

D = Path("/fotos")


def names(pairing):
    return {img.name: (vid.name if vid else None) for img, vid in pairing.assets}


def ignored(pairing):
    return {f.name: r for f, r in pairing.ignored}


def test_pairs_same_basename_case_insensitive():
    p = pair_live_photos([D / "IMG_1.heic", D / "IMG_1.MOV", D / "IMG_2.HEIC"])
    assert names(p) == {"IMG_1.heic": "IMG_1.MOV", "IMG_2.HEIC": None}
    assert p.ignored == []


def test_jpeg_live_photo():
    p = pair_live_photos([D / "IMG_9.JPG", D / "IMG_9.MOV"])
    assert names(p) == {"IMG_9.JPG": "IMG_9.MOV"}


def test_standalone_video_is_ignored_with_reason():
    p = pair_live_photos([D / "IMG_1.HEIC", D / "IMG_5.MOV", D / "clip.mp4"])
    assert names(p) == {"IMG_1.HEIC": None}
    assert set(ignored(p)) == {"IMG_5.MOV", "clip.mp4"}
    assert all("vídeo suelto" in r for r in ignored(p).values())


def test_content_identifier_mismatch_prevents_pairing():
    img, vid = D / "IMG_1.HEIC", D / "IMG_1.MOV"
    p = pair_live_photos([img, vid], {img: "AAA", vid: "BBB"})
    assert names(p) == {"IMG_1.HEIC": None}
    assert "IMG_1.MOV" in ignored(p)


def test_content_identifier_pairs_different_names():
    img, vid = D / "IMG_1.HEIC", D / "IMG_E1.MOV"
    p = pair_live_photos([img, vid], {img: "AAA", vid: "AAA"})
    assert names(p) == {"IMG_1.HEIC": "IMG_E1.MOV"}
    assert p.ignored == []


def test_heic_preferred_over_jpeg_and_jpeg_stays_as_photo():
    p = pair_live_photos([D / "IMG_3.JPG", D / "IMG_3.HEIC", D / "IMG_3.MOV"])
    assert names(p) == {"IMG_3.HEIC": "IMG_3.MOV", "IMG_3.JPG": None}


def test_same_name_in_different_folders_does_not_pair():
    p = pair_live_photos([D / "a" / "IMG_1.HEIC", D / "b" / "IMG_1.MOV"])
    assert names(p) == {"IMG_1.HEIC": None}
    assert "IMG_1.MOV" in ignored(p)


def test_unsupported_files_are_ignored():
    p = pair_live_photos([D / "IMG_1.HEIC", D / "notas.txt", D / "IMG_1.AAE"])
    assert names(p) == {"IMG_1.HEIC": None}
    assert ignored(p) == {"IMG_1.AAE": "formato no soportado", "notas.txt": "formato no soportado"}
