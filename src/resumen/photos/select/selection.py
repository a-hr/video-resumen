"""Selección final: apertura/cierre, reparto por momentos, MMR y orden (lógica pura)."""

from __future__ import annotations

from collections.abc import Callable

from .moments import allocate, build_moments

Similarity = Callable[[str, str], float]

CLOSER_SCENES = ("group", "selfie", "sunset")
PEOPLE_SCENES = {"group", "selfie", "portrait"}


def mmr(
    cands: list[str],
    rel: dict[str, float],
    div: Similarity,
    k: int,
    lam: float,
    already: list[str],
    allowed: Callable[[str, list[str]], bool] | None = None,
) -> list[str]:
    """Maximal marginal relevance: equilibra puntuación y variedad frente a lo ya elegido.

    `allowed(c, elegidas)` puede vetar candidatas (p. ej. casi duplicadas o flojas); si no
    queda ninguna permitida, devuelve menos de k.
    """
    chosen: list[str] = []
    pool = list(cands)
    while pool and len(chosen) < k:
        ref = already + chosen
        ok = [c for c in pool if allowed is None or allowed(c, ref)]
        if not ok:
            break
        best = max(ok, key=lambda c: (mmr_value(c, rel, div, lam, ref), c))
        chosen.append(best)
        pool.remove(best)
    return chosen


def mmr_value(c: str, rel: dict[str, float], div: Similarity, lam: float, ref: list[str]) -> float:
    return lam * rel[c] - (1 - lam) * max((div(c, s) for s in ref), default=0.0)


def fix_adjacent(order: list[str], sim: Similarity, thr: float, moment_of: dict[str, int]) -> list[str]:
    """Evita dos planos muy parecidos seguidos intercambiando dentro del mismo momento."""
    order = list(order)
    for i in range(len(order) - 1):
        if sim(order[i], order[i + 1]) <= thr:
            continue
        for j in range(i + 2, len(order)):
            if moment_of.get(order[j]) != moment_of.get(order[i + 1]):
                break
            if sim(order[i], order[j]) <= thr:
                order[i + 1], order[j] = order[j], order[i + 1]
                break
    return order


def pick_opener(
    items: list[dict], min_prob: float, min_total: float, scenes: tuple[str, ...], prefer_faces: bool = False
) -> str | None:
    """Plano fuerte para abrir, de una de esas escenas. Las caras protagonistas restan o,
    con `prefer_faces`, suman."""
    best, best_val = None, -1.0
    for it in items:
        p = min(1.0, sum(it["scene"].get(s, 0.0) for s in scenes))
        if p < min_prob or it["total"] < min_total:
            continue
        people = it.get("people", 0.0)
        face_factor = (0.4 + 0.6 * people) if prefer_faces else (1 - 0.5 * people)
        val = it["total"] * (0.4 + 0.6 * p) * face_factor
        if val > best_val:
            best, best_val = it["id"], val
    return best


def closer_signal(it: dict, scenes: tuple[str, ...] = CLOSER_SCENES) -> float:
    """Cuánto «suena a final»: grupo, selfie de varias personas, atardecer…"""
    sc, faces = it["scene"], it.get("faces", 0)
    people = sum(sc.get(s, 0.0) for s in scenes if s in PEOPLE_SCENES and (s != "selfie" or faces >= 2))
    other = max((sc.get(s, 0.0) for s in scenes if s not in PEOPLE_SCENES), default=0.0)
    return min(1.0, max(people, other, 1.0 if faces >= 3 else 0.0))


def pick_closer(
    items: list[dict],
    min_prob: float,
    last_fraction: float,
    exclude: set[str],
    div: Similarity,
    min_total: float = 0.0,
    scenes: tuple[str, ...] = CLOSER_SCENES,
) -> str | None:
    """Plano para cerrar, del final del viaje: grupo/atardecer si lo hay; si no, el más fuerte."""
    if not items:
        return None
    t0, t1 = items[0]["ts"], items[-1]["ts"]
    late = [
        it
        for it in items
        if it["ts"] >= t1 - (t1 - t0) * last_fraction and it["id"] not in exclude and it["total"] >= min_total
    ]
    if not late:
        return None

    def value(it: dict, p: float) -> float:
        penalty = max((div(it["id"], e) for e in exclude), default=0.0)
        return it["total"] * (0.4 + 0.6 * p) * (1 - 0.5 * penalty)

    themed = [it for it in late if closer_signal(it, scenes) >= min_prob]
    if themed:
        return max(themed, key=lambda it: (value(it, closer_signal(it, scenes)), it["id"]))["id"]
    return max(late, key=lambda it: (value(it, 0.0), it["id"]))["id"]


class _Body:
    """Los planos entre la apertura y el cierre: qué hay elegido de cada momento y qué queda."""

    def __init__(
        self, moments: list[list[dict]], roles: list[str], weak: float, scfg: dict, sim: Similarity, div: Similarity
    ):
        self.total = {it["id"]: it["total"] for m in moments for it in m}
        self.weak, self.scfg, self.sim, self.div = weak, scfg, sim, div
        self.picks = [[it["id"] for it in m if it["pinned"]] for m in moments]
        self.rests = [[it["id"] for it in m if not it["pinned"]] for m in moments]
        self.selected = roles + [i for p in self.picks for i in p]
        self.similar_fill: list[str] = []

    # Qué se admite junto a lo ya elegido (`ref`), de menos a más exigente

    def _distinct(self, c: str, ref: list[str]) -> bool:
        return all(self.sim(c, s) < self.scfg["redundant_cos"] for s in ref)

    def _decent(self, c: str, ref: list[str]) -> bool:
        """No es floja; parecida vale, casi idéntica nunca."""
        return self.total[c] >= self.weak and all(self.sim(c, s) < self.scfg["near_dup_cos"] for s in ref)

    def _strict(self, c: str, ref: list[str]) -> bool:
        return self._decent(c, ref) and self._distinct(c, ref)

    def _best(self, k: int, n: int, allowed: Callable[[str, list[str]], bool] | None) -> list[str]:
        """Las n mejores que quedan en el momento k (menos si no hay bastantes admitidas)."""
        return mmr(self.rests[k], self.total, self.div, n, self.scfg["mmr_lambda"], self.selected, allowed)

    def _take(self, k: int, ids: list[str]) -> None:
        self.picks[k] += ids
        self.selected += ids
        self.rests[k] = [i for i in self.rests[k] if i not in ids]

    def fill_quotas(self, quotas: list[int]) -> None:
        """Cada momento llena su cupo solo con fotos distintas y no flojas. Mínimo una por momento:
        si no hay ninguna así, vale una parecida o floja antes que dejarlo fuera."""
        for k, quota in enumerate(quotas):
            got = self._best(k, max(0, quota - len(self.picks[k])), self._strict)
            if not got and not self.picks[k] and quota > 0:
                tries = (self._best(k, 1, allowed) for allowed in (self._decent, self._distinct, None))
                got = next(filter(None, tries), [])
            self._take(k, got)

    def fill_gaps(self, n: int) -> None:
        """Los huecos van a la mejor candidata de cualquier momento: primero distintas, luego
        parecidas (nunca seguidas). Las flojas no rellenan: mejor menos planos y más largos."""
        for allowed in (self._strict, self._decent):
            while sum(map(len, self.picks)) < n:
                best = [(k, c) for k in range(len(self.rests)) for c in self._best(k, 1, allowed)]
                if not best:
                    break
                lam = self.scfg["mmr_lambda"]
                k, c = max(best, key=lambda kc: mmr_value(kc[1], self.total, self.div, lam, self.selected))
                self._take(k, [c])
                if allowed == self._decent:
                    self.similar_fill.append(c)


def _pick_roles(dated: list[dict], scfg: dict, weak: float, div: Similarity) -> tuple[str | None, str | None]:
    """(apertura, cierre)."""
    opener = pick_opener(
        dated,
        scfg["opener_min_prob"],
        weak,
        tuple(scfg["opener_scenes"]),
        prefer_faces=scfg["opener_faces"] == "prefer",
    )
    exclude = {opener} if opener else set()
    last = scfg["closer_last_fraction"]
    return opener, pick_closer(dated, scfg["closer_min_prob"], last, exclude, div, weak, tuple(scfg["closer_scenes"]))


def choose(pool: list[dict], n: int, cfg: dict, sim: Similarity, div: Similarity) -> dict:
    """Elige y ordena los planos.

    `pool`: fotos elegibles + fijadas, en orden cronológico (ver `inputs.candidate_pool`).
    `sim`: coseno CLIP real (para evitar planos parecidos seguidos).
    `div`: parecido reescalado 0–1 para MMR (0 = claramente distintas).
    """
    scfg = cfg["selection"]
    n = max(sum(it["pinned"] for it in pool), min(n, len(pool)))
    dated = [it for it in pool if not it["undated"]]
    undated_pinned = [it["id"] for it in pool if it["undated"] and it["pinned"]]
    scores = sorted(it["total"] for it in dated)
    weak = scfg["weak_score_ratio"] * (scores[len(scores) // 2] if scores else 0.0)

    opener, closer = _pick_roles(dated, scfg, weak, div) if n >= 3 else (None, None)
    roles = [r for r in (opener, closer) if r]
    rest = [it for it in dated if it["id"] not in roles]
    body_n = max(0, n - len(roles) - len(undated_pinned))
    moments = [[rest[i] for i in m] for m in build_moments(rest, scfg, max_moments=max(1, body_n // 2))]
    moment_of = {it["id"]: k for k, m in enumerate(moments) for it in m}

    body = _Body(moments, roles, weak, scfg, sim, div)
    if moments:
        pinned = [len(p) for p in body.picks]
        body.fill_quotas(allocate([len(m) for m in moments], body_n, pinned, scfg["allocation_power"]))
    body.fill_gaps(body_n)

    ts = {it["id"]: it["ts"] for it in pool}
    middle = sorted((i for p in body.picks for i in p), key=lambda i: (ts[i], i))
    middle = fix_adjacent(middle, sim, scfg["adjacent_max_cos"], moment_of)
    return {
        "order": ([opener] if opener else []) + middle + undated_pinned + ([closer] if closer else []),
        "opener": opener,
        "closer": closer,
        "moments": [{"items": [it["id"] for it in m], "quota": len(p)} for m, p in zip(moments, body.picks)],
        "moment_of": moment_of,
        "similar_fill": body.similar_fill,  # rellenos parecidos a otra elegida: no había alternativas
    }
