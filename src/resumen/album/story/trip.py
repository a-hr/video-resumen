"""El viaje: sus fotos en orden con dónde se hizo cada una, los tramos (capítulos) y cómo se llama cada sitio."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable

from resumen.album.maps.coast import ensure_land
from resumen.album.places.gazetteer import Gazetteer
from resumen.core.text import fold_name

from .candidates import Candidates
from .naming import alias_geo, mode_name, scene_title
from .structure import anchor, build_chapters, build_scenes, fill_gps, trip_outliers


class Trip:
    """`photos` y `gps` van a la par; los tramos y escenas son listas de índices en ellas."""

    def __init__(self, cand: Candidates, log: Callable[[str], None]):
        album = cand.cfg["album"]
        self.cfg, self.geo_cfg, self.aliases = album["structure"], album["geo"], cand.cfg.get("place_aliases", {})
        self.folder_name = cand.assets_doc["name"]
        self.given_name = cand.assets_doc.get("trip_name")  # el que le ha puesto el usuario
        self._wanted = None if cand.manual is None else set(cand.manual)

        dated = [it for it in cand.pool if not it["undated"]]
        out = trip_outliers(dated, self.cfg["trip_gap_days"], self.cfg["outlier_max_fraction"])
        self.outliers = [dated[k]["id"] for k in sorted(out)]
        self.photos = [it for k, it in enumerate(dated) if k not in out]
        self.gps = fill_gps(self.photos, self.cfg["gps_fill_minutes"] * 60)

        self.countries = sorted({it["place"]["country"] for it in self.photos if it.get("place")})
        points = [(g["lat"], g["lon"]) for g in self.gps if g]
        self.gazetteer = Gazetteer.for_trip(self.countries, points, self.geo_cfg, log)
        if album["maps"]["coast"]:
            ensure_land(album["maps"]["coast_source"], log)
        for it, g in zip(self.photos, self.gps):
            geo = self.gazetteer.describe(g["lat"], g["lon"], self.geo_cfg) if g else {}
            it["geo"] = alias_geo(geo, self.aliases)
            it["gps_inferred"] = bool(g and not it.get("gps"))
        self.chapters = build_chapters(self.photos, self.gps, self.cfg)

    @property
    def ids(self) -> list[str]:
        return [it["id"] for it in self.photos]

    def center(self, idx: list[int]) -> dict | None:
        return anchor(idx, self.gps)

    def bookable(self, idx: Iterable[int]) -> list[dict]:
        """Las fotos de un tramo que pueden ir en el libro (en modo manual, solo las elegidas)."""
        return [self.photos[i] for i in idx if self._wanted is None or self.photos[i]["id"] in self._wanted]

    # --- nombres ---------------------------------------------------------------

    def spanish(self, name: str | None, where: dict | None) -> str | None:
        if not name:
            return None
        near = self.geo_cfg["city_match_km"]
        es = self.gazetteer.spanish_name(name, where["lat"], where["lon"], near) if where else None
        return self.aliases.get(name) or es or name

    def city_of(self, idx: list[int]) -> str | None:
        """La ciudad de la mayoría de las fotos; si no la hay, su región."""
        places = [self.photos[i]["place"] for i in idx if self.photos[i].get("place")]
        if not places:
            return None
        name, n = Counter(p["city"] for p in places).most_common(1)[0]
        if n / len(places) < self.geo_cfg["city_majority"]:
            name = Counter(p["region"] for p in places).most_common(1)[0][0] or name
        return self.spanish(name, self.center(idx))

    def chapter_name(self, idx: list[int]) -> str:
        """La ciudad grande en la que se está (Roma, aunque reverse_geocoder diga «Vatican City» en
        algunas fotos); si no hay, la ciudad o región mayoritaria."""
        c, near = self.center(idx), self.geo_cfg["chapter_city_km"]
        big = self.gazetteer.big_city(c["lat"], c["lon"], near, self.geo_cfg["big_city_population"]) if c else None
        name = (self.aliases.get(big.name) or big.name) if big else self.city_of(idx)
        return name or self.given_name or self.folder_name

    def scene_name(self, chapter: str, idx: list[int], avoid: Iterable[str] = ()) -> str | None:
        geos = [self.photos[i]["geo"] for i in idx]
        fallbacks = (lambda: self.city_of(idx), lambda: mode_name([g.get("town") for g in geos]))
        return scene_title(geos, (chapter, *avoid), self.geo_cfg, fallbacks)

    def scenes(self, raw_chapter: dict, chapter: str, most: int) -> list[dict]:
        """Escenas de un capítulo, con nombres distintos: si una repite el de otra (el mismo sitio por la
        mañana y por la tarde), busca otro y, si no lo hay, queda sin nombre."""
        scenes = build_scenes(
            raw_chapter, self.photos, self.gps, self.cfg, lambda idx: self.scene_name(chapter, idx), max_scenes=most
        )
        used: list[str] = []
        for s in scenes:
            if s["kind"] == "base" and s["name"] and fold_name(s["name"]) in {fold_name(u) for u in used}:
                s["name"] = self.scene_name(chapter, s["items"], used)
            if s["name"]:
                used.append(s["name"])
        return scenes
