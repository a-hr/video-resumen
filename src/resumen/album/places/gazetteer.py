"""Nomenclátor offline de barrios, poblaciones y monumentos (GeoNames, CC BY 4.0).

reverse_geocoder solo da ciudades. Para nombrar capítulos y escenas («Venecia», «Alfama»,
«Coliseo») se usan los volcados de cada país del viaje (`countries`). Si no hay red, se sigue
solo con las ciudades.

Fama: GeoNames no la da, pero el número de nombres alternativos de un lugar (en otros
idiomas) es un buen indicador: Coliseo 86, Panteón 53, una fuente anónima o un hotel, 0.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from resumen.core.text import fold_name

from .countries import BARRIO, COLUMNS, LANDMARK, LANDMARK_WEIGHT, TOWN, ensure_country

FIELDS = {**COLUMNS, "name_es": str, "name_local": str}
KM_PER_DEG_LAT, KM_PER_DEG_LON = 110.57, 111.32  # la longitud, en el ecuador: × cos(latitud)


@dataclass
class Place:
    name: str
    code: str
    kind: int
    lat: float
    lon: float
    km: float
    fame: int = 0
    population: int = 0


def km_between(lat1: float, lon1: float, lat2, lon2):
    """Distancia equirectangular (km): exacta de sobra a escala de ciudad. Acepta arrays."""
    x = (np.asarray(lon2) - lon1) * math.cos(math.radians(lat1)) * KM_PER_DEG_LON
    y = (np.asarray(lat2) - lat1) * KM_PER_DEG_LAT
    return np.hypot(x, y)


def fame_norm(fame) -> np.ndarray:
    """0 (desconocido) … 1 (muy conocido: ≥ 30 nombres alternativos)."""
    return np.minimum(1.0, np.log1p(np.asarray(fame, dtype=float)) / math.log1p(30))


def spanish_ok(local: str, es: str) -> bool:
    """Nombre en español aceptable: no vale si solo añade palabras al local («Ciudad de Siena»)."""
    a, b = fold_name(local), fold_name(es)
    return bool(b) and (a == b or a not in b)


def minute_rounded(x: np.ndarray) -> np.ndarray:
    """Coordenadas redondeadas al minuto de arco (entradas antiguas de GeoNames: ±1,8 km)."""
    m = np.asarray(x, dtype=float) * 60
    return np.abs(m - np.round(m)) < 2e-3


class Gazetteer:
    """Consultas por cercanía sobre lo que cae en la zona del viaje.

    Las entradas con coordenadas redondeadas al minuto son imprecisas (un puerto puede salir
    a 1 km de donde está): cuentan como si estuvieran `rough_penalty_km` más lejos.
    """

    def __init__(self, data: dict[str, np.ndarray], cfg: dict | None = None):
        cfg = cfg or {}
        n = len(data["name"])
        self.d = {k: data[k] if k in data else np.zeros(n, dtype=t) for k, t in FIELDS.items()}
        self.cfg = cfg
        self.penalty = np.where(
            minute_rounded(self.d["lat"]) & minute_rounded(self.d["lon"]), cfg.get("rough_penalty_km", 0.0), 0.0
        )
        self.fame = fame_norm(self.d["fame"])
        self._idx: dict = {}

    @classmethod
    def empty(cls) -> Gazetteer:
        return cls({k: np.array([], dtype=t) for k, t in FIELDS.items()})

    @classmethod
    def for_trip(
        cls,
        countries: list[str],
        points: list[tuple[float, float]],
        cfg: dict,
        log: Callable[[str], None] = lambda m: None,
    ) -> Gazetteer:
        if not points:
            return cls.empty()
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        m = cfg["margin_km"]
        lat0, lat1 = min(lats) - m / KM_PER_DEG_LAT, max(lats) + m / KM_PER_DEG_LAT
        dlon = m / (KM_PER_DEG_LON * max(0.1, math.cos(math.radians(sum(lats) / len(lats)))))
        lon0, lon1 = min(lons) - dlon, max(lons) + dlon
        parts = []
        for cc in sorted(set(countries)):
            path = ensure_country(cc, cfg, log)
            if path is None:
                continue
            with np.load(path) as z:
                d = {k: z[k] for k in z.files}
            keep = (d["lat"] >= lat0) & (d["lat"] <= lat1) & (d["lon"] >= lon0) & (d["lon"] <= lon1)
            parts.append({k: v[keep] for k, v in d.items()})
        if not parts:
            return cls.empty()
        return cls({k: np.concatenate([p[k] for p in parts]) for k in parts[0]}, cfg)

    def __len__(self) -> int:
        return len(self.d["name"])

    def _subset(self, kinds: tuple[int, ...], min_population: int = 0, max_population: int | None = None) -> np.ndarray:
        key = (kinds, min_population, max_population)
        if key not in self._idx:
            mask = np.isin(self.d["kind"], kinds) & (self.d["population"] >= min_population)
            if max_population is not None:
                mask &= self.d["population"] < max_population
            self._idx[key] = np.flatnonzero(mask)
        return self._idx[key]

    def display_name(self, i: int) -> str:
        """Cómo se escribe en el álbum: en español los monumentos y las poblaciones conocidas
        (Venecia, Mantua, Coliseo); los barrios, en su idioma (Alfama, Trastevere)."""
        name, es, kind = str(self.d["name"][i]), str(self.d["name_es"][i]), int(self.d["kind"][i])
        if kind == LANDMARK:
            return es or str(self.d["name_local"][i]) or name
        if not es or kind == BARRIO:
            return name
        big = self.d["population"][i] >= self.cfg.get("spanish_min_population", 50000)
        known = big or self.d["fame"][i] >= self.cfg.get("spanish_min_fame", 4)
        return es if known and spanish_ok(name, es) else name

    def _place(self, i: int, km: float) -> Place:
        return Place(
            self.display_name(i),
            str(self.d["code"][i]),
            int(self.d["kind"][i]),
            float(self.d["lat"][i]),
            float(self.d["lon"][i]),
            round(float(km), 3),
            int(self.d["fame"][i]),
            int(self.d["population"][i]),
        )

    def nearest(
        self, lat: float, lon: float, kinds: tuple[int, ...], max_km: float, max_population: int | None = None
    ) -> Place | None:
        idx = self._subset(kinds, 0, max_population)
        if not len(idx):
            return None
        dist = km_between(lat, lon, self.d["lat"][idx], self.d["lon"][idx]) + self.penalty[idx]
        j = int(np.argmin(dist))
        if dist[j] > max_km:
            return None
        return self._place(int(idx[j]), dist[j])

    def _landmarks(self, lat: float, lon: float, max_km: float):
        """Monumentos a su alcance: (índices, distancias, alcanzables, peso, fama 0–1).

        Los muy conocidos se admiten algo más lejos (un anfiteatro o un foro son grandes y su
        punto está en el centro); los anónimos tienen que estar al lado.
        """
        idx = self._subset((LANDMARK,))
        if "_w" not in self._idx:
            self._idx["_w"] = np.array([LANDMARK_WEIGHT.get(str(c), 0.5) for c in self.d["code"][idx]])
        w, fame = self._idx["_w"], self.fame[idx]
        reach = max_km * (0.7 + 0.6 * fame)
        dist = km_between(lat, lon, self.d["lat"][idx], self.d["lon"][idx]) + self.penalty[idx]
        return idx, dist, dist <= reach, w, fame, reach

    def landmark(self, lat: float, lon: float, max_km: float) -> Place | None:
        """El monumento que mejor «nombra» el sitio: importante por tipo, conocido y cerca."""
        idx, dist, ok, w, fame, reach = self._landmarks(lat, lon, max_km)
        if not ok.any():
            return None
        val = np.where(ok, w * (0.35 + 0.65 * fame) * (1 - 0.6 * dist / reach), -1)
        j = int(np.argmax(val))
        return self._place(int(idx[j]), dist[j])

    def famous_near(self, lat: float, lon: float, max_km: float, min_fame: int) -> list[str]:
        """Monumentos de primera (peso 1) y famosos a su alcance, del más al menos conocido.

        Cada foto «vota» por todos: en el Foro Romano, unas fotos están junto al Arco de Tito
        y otras junto a un templo, pero todas votan por el Foro, que titula la escena.
        """
        idx, dist, ok, w, fame, reach = self._landmarks(lat, lon, max_km)
        ok &= (w >= 1.0) & (self.d["fame"][idx] >= min_fame)
        found = np.flatnonzero(ok)
        found = found[np.argsort(-self.d["fame"][idx][found], kind="stable")]
        return list(dict.fromkeys(self.display_name(int(idx[j])) for j in found))

    def big_city(self, lat: float, lon: float, max_km: float, min_population: int) -> Place | None:
        """La ciudad grande en la que se está (la más poblada a menos de `max_km`)."""
        idx = self._subset((TOWN,), min_population)
        if not len(idx):
            return None
        dist = km_between(lat, lon, self.d["lat"][idx], self.d["lon"][idx])
        ok = np.flatnonzero(dist <= max_km)
        if not len(ok):
            return None
        j = int(ok[np.argmax(self.d["population"][idx][ok])])
        return self._place(int(idx[j]), dist[j])

    def spanish_name(self, name: str, lat: float, lon: float, max_km: float) -> str | None:
        """Nombre para el álbum de una población que da reverse_geocoder («Mantova» → «Mantua»),
        reconociéndola por su nombre, el ASCII o los alternativos, si está cerca."""
        idx = self._subset((TOWN,))
        if not len(idx):
            return None
        target = fold_name(name)
        dist = km_between(lat, lon, self.d["lat"][idx], self.d["lon"][idx])
        for j in np.argsort(dist):
            if dist[j] > max_km:
                break
            i = int(idx[j])
            names = {fold_name(str(self.d["name"][i])), fold_name(str(self.d["ascii"][i]))}
            names |= {fold_name(a) for a in str(self.d["alts"][i]).split("|") if a}
            if target in names:
                return self.display_name(i)
        return None

    def describe(self, lat: float, lon: float, cfg: dict) -> dict:
        """Zona (barrio o pueblo), población, monumento y monumentos famosos cercanos de una
        foto (cada uno puede faltar).

        La zona es lo más cercano entre barrios (PPLX) y núcleos pequeños: en Lisboa
        «Baixa» o «Chiado» son núcleos y dicen más que la parroquia («Mártires»). Las
        ciudades grandes no cuentan como zona: su punto está en el centro y lo taparía todo.
        """
        out = {}
        big = cfg["big_city_population"]
        for key, place in (
            ("area", self.nearest(lat, lon, (BARRIO, TOWN), cfg["neighborhood_km"], big)),
            ("town", self.nearest(lat, lon, (TOWN,), cfg["town_km"])),
            ("landmark", self.landmark(lat, lon, cfg["landmark_km"])),
        ):
            if place:
                out[key] = place.name
                out[f"{key}_km"] = place.km
        famous = self.famous_near(lat, lon, cfg["landmark_km"], cfg["landmark_title_fame"])
        if famous:
            out["famous"] = famous
        return out
