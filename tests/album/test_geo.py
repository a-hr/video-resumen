import zipfile

import numpy as np

from resumen.album.places import countries
from resumen.album.places.countries import BARRIO, LANDMARK, TOWN, ensure_country, parse_country
from resumen.album.places.gazetteer import Gazetteer, minute_rounded, spanish_ok
from resumen.album.story.naming import alias_geo, scene_title
from resumen.core import paths

CFG = {
    "neighborhood_km": 0.7,
    "big_city_population": 100000,
    "town_km": 4.0,
    "landmark_km": 0.3,
    "rough_penalty_km": 0.8,
    "spanish_min_population": 50000,
    "spanish_min_fame": 4,
    "landmark_title_fame": 10,
}
NCFG = {"landmark_title_fame": 10, "landmark_title_share": 0.3, "landmark_at_share": 0.6, "landmark_often_share": 0.4}


def row(gid, name, lat, lon, fclass, code, pop=0, alts=0, alt_names=None):
    names = alt_names or [f"{name}{k}" for k in range(alts)]
    f = [str(gid), name, name, ",".join(names), str(lat), str(lon), fclass, code, "IT", "", "", "", "", "", str(pop)]
    return "\t".join(f + ["", "", "Europe/Rome", "2024-01-01"]) + "\n"


def alt(gid, lang, name, preferred="", colloquial="", historic=""):
    return "\t".join(["1", str(gid), lang, name, preferred, "", colloquial, historic, "", ""]) + "\n"


MAIN = [
    row(1, "Venice", 45.4371, 12.3327, "P", "PPLA", 258685, alt_names=["Venezia", "Venecia", "Venedig"]),
    row(2, "Cannaregio", 45.4440, 12.3270, "P", "PPLX"),
    row(3, "Siena", 43.3186, 11.3306, "P", "PPLA2", 53772, alts=36),
    row(4, "Mantova", 45.1647, 10.7975, "P", "PPLA2", 47810, alts=4),
    row(5, "Pantheon", 41.8986, 12.4769, "S", "ANS", alts=53),
    row(6, "Fontana del Pantheon", 41.8993, 12.4769, "S", "MNMT"),
    row(7, "Some River", 45.70, 12.20, "H", "STM"),  # no interesa
    row(8, "Vila Rasa", 45.70, 12.15, "P", "PPL"),  # coordenadas redondeadas al minuto
    row(9, "Hotel Pantheon", 41.8987, 12.4770, "S", "HTL"),  # hoteles fuera
    row(10, "Castel Sant'Angelo", 41.9031, 12.4663, "S", "CSTL", alts=11),
    row(11, "Spanish Steps", 41.9060, 12.4828, "S", "MNMT", alts=12),
]
ALT = [
    alt(1, "es", "Venecia", preferred="1"),
    alt(1, "es", "Venècia", colloquial="1"),
    alt(3, "es", "Ciudad de Siena"),
    alt(4, "es", "Mantua"),
    alt(5, "es", "Panteón de Agripa"),
    alt(10, "es", "Mausoleo de Adriano"),
    alt(10, "es", "Castillo Sant'Angelo"),
    alt(11, "it", "Scalinata della Trinità dei Monti"),
    alt(11, "it", "Scalinata di Piazza di Spagna", "1"),
]


def gaz():
    return Gazetteer(parse_country(MAIN, ALT, "it"), CFG)


def test_parse_keeps_places_fame_and_spanish_names():
    d = parse_country(MAIN, ALT, "it")
    assert list(d["name"])[:7] == [
        "Venice",
        "Cannaregio",
        "Siena",
        "Mantova",
        "Pantheon",
        "Fontana del Pantheon",
        "Vila Rasa",
    ]
    assert list(d["kind"])[:7] == [TOWN, BARRIO, TOWN, TOWN, LANDMARK, LANDMARK, TOWN]
    assert d["fame"][4] == 53 and d["name_es"][0] == "Venecia"
    assert "Venezia" in d["alts"][0]


def test_spanish_only_when_known_and_not_padded():
    assert spanish_ok("Venice", "Venecia") and not spanish_ok("Siena", "Ciudad de Siena")
    g = gaz()
    assert [g.display_name(i) for i in range(4)] == ["Venecia", "Cannaregio", "Siena", "Mantua"]


def test_landmarks_in_spanish_else_local_language():
    g = gaz()
    names = {str(n): g.display_name(i) for i, n in enumerate(g.d["name"])}
    assert names["Castel Sant'Angelo"] == "Castillo Sant'Angelo"  # el que más se parece
    assert names["Spanish Steps"] == "Scalinata di Piazza di Spagna"  # sin español: italiano preferido
    assert names["Fontana del Pantheon"] == "Fontana del Pantheon"


def test_reverse_geocoder_names_are_recognised_by_alternates():
    assert gaz().spanish_name("Venezia", 45.44, 12.33, 10) == "Venecia"
    assert gaz().spanish_name("Venezia", 41.9, 12.5, 10) is None  # lejos: no es esa


def test_big_city_names_the_chapter():
    assert gaz().big_city(45.44, 12.33, 8, 100000).name == "Venecia"
    assert gaz().big_city(43.32, 11.33, 8, 100000) is None  # Siena: ninguna grande cerca


def test_famous_landmark_beats_closer_anonymous_one():
    d = gaz().describe(41.8992, 12.4769, CFG)  # más cerca de la fuente que del Panteón
    assert d["landmark"] == "Panteón de Agripa" and d["famous"] == ["Panteón de Agripa"]


def test_area_skips_big_city_point_and_rough_entries():
    g = gaz()
    assert g.describe(45.4442, 12.3272, CFG)["area"] == "Cannaregio"
    assert minute_rounded(np.array([45.70, 45.1647])).tolist() == [True, False]
    near_rough = (45.7015, 12.1505)  # a ~0,2 km de «Vila Rasa» (imprecisa)
    assert g.describe(*near_rough, CFG).get("area") != "Vila Rasa"
    assert (
        Gazetteer(parse_country(MAIN, ALT, "it"), {**CFG, "rough_penalty_km": 0}).describe(*near_rough, CFG)["area"]
        == "Vila Rasa"
    )


def test_famous_only_counts_major_well_known_monuments():
    g = gaz()
    assert g.describe(41.8992, 12.4769, CFG)["famous"] == ["Panteón de Agripa"]
    assert g.famous_near(41.9060, 12.4828, 0.3, 10) == ["Scalinata di Piazza di Spagna"]
    assert g.famous_near(45.70, 12.20, 0.3, 10) == []


def geo(area=None, lm=None, famous=()):
    return {"area": area, "landmark": lm, "famous": list(famous)}


def test_scene_title_prefers_famous_landmark_then_area():
    forum = (
        [geo("Campitelli", "Arco de Tito", ["Foro Romano", "Arco de Tito"])] * 3
        + [geo("Campitelli", "Templo", ["Foro Romano", "Templo"])] * 2
        + [geo("Campitelli")] * 5
    )
    assert scene_title(forum, "Roma", NCFG) == "Foro Romano"  # el famoso reúne los votos
    assert scene_title(forum, ("Roma", "Foro Romano"), NCFG) == "Arco de Tito"
    minor = [geo("Dorsoduro", "Palazzo Zenobio")] * 5 + [geo("Dorsoduro")] * 5
    assert scene_title(minor, "Venecia", NCFG) == "Dorsoduro"
    villa = [geo("Dorsoduro", "Ca' Rezzonico")] * 9 + [geo("San Polo")]
    assert scene_title(villa, "Venecia", NCFG) == "Ca' Rezzonico"


def test_famous_square_does_not_hide_the_neighbourhood():
    # «famous» solo guarda monumentos de primera: una plaza famosa no lo es
    walk = [geo("Baixa", "Praça da Liberdade")] * 4 + [geo("Baixa")] * 6
    assert scene_title(walk, "Oporto", NCFG) == "Baixa"
    square = [geo("Baixa", "Praça da Liberdade")] * 7 + [geo("Baixa")] * 3
    assert scene_title(square, "Oporto", NCFG) == "Praça da Liberdade"


def test_scene_title_never_repeats_the_chapter_or_other_scenes():
    siena = [geo("Siena")] * 8
    assert scene_title(siena, "Siena", NCFG) is None
    assert scene_title(siena, "Siena", NCFG, (lambda: "Monteriggioni",)) == "Monteriggioni"
    later = [geo("Dorsoduro", "Palazzo Zenobio")] * 6 + [geo("Dorsoduro")] * 4
    assert scene_title(later, ("Venecia", "Dorsoduro"), NCFG) == "Palazzo Zenobio"


def test_aliases_reach_areas_and_landmarks():
    geo = {
        "area": "Dorsoduro",
        "area_km": 0.05,
        "landmark": "Bridge of Sighs",
        "landmark_km": 0.1,
        "famous": ["Bridge of Sighs", "Coliseo"],
    }
    out = alias_geo(geo, {"Bridge of Sighs": "Puente de los Suspiros"})
    assert out["landmark"] == "Puente de los Suspiros" and out["famous"] == ["Puente de los Suspiros", "Coliseo"]
    assert out["area"] == "Dorsoduro" and out["area_km"] == 0.05


def test_country_is_downloaded_once_and_leaves_no_rests(tmp_path, monkeypatch):
    asked = []

    def fake_download(url, dest, max_bytes):
        asked.append(url)
        if "alternatenames" in url:
            raise OSError("sin red")
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("IT.txt", "".join(MAIN))

    monkeypatch.setattr(paths, "GEO", tmp_path)
    monkeypatch.setattr(countries, "download", fake_download)
    cfg = {**CFG, "max_download_mb": 1, "source": "https://ejemplo.test", "margin_km": 5}
    log = []
    assert ensure_country("IT", cfg, log.append) == ensure_country("IT", cfg, log.append)
    assert len(asked) == 2 and [p.suffix for p in tmp_path.iterdir()] == [".npz"]
    assert any("Sin nombres alternativos" in m for m in log)  # no es grave: se sigue con los locales
    trip = Gazetteer.for_trip(["IT"], [(41.90, 12.47)], cfg)
    assert trip.landmark(41.8986, 12.4769, 0.3).name == "Pantheon" and trip.big_city(41.9, 12.47, 8, 100000) is None


def test_without_network_there_are_no_places(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "GEO", tmp_path / "geo")
    log = []
    cfg = {**CFG, "max_download_mb": 1, "source": "https://ejemplo.test", "margin_km": 5}
    assert len(Gazetteer.for_trip(["IT"], [(41.90, 12.47)], cfg, log.append)) == 0
    assert "se usarán solo las ciudades" in log[-1]
