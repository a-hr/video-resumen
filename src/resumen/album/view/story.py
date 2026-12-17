"""Vista HTML de la estructura del álbum (story.json): capítulos, escenas y fotos elegidas.

Fichero local (.cache/<carpeta>/story.html) que referencia las miniaturas de .cache/derived/
por ruta relativa. Las fotos no salen del equipo.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from pathlib import Path

from resumen.core.html import rel_url
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache

from .elements import cycle_color
from .story_map import route_svg
from .template import fill_page

SHOT_ES = {"wide": "general", "people": "gente", "detail": "detalle"}
KIND_ES = {"base": "", "excursion": "Excursión", "transit": "En ruta"}
ROLE_ES = {"cover": "Portada", "closer": "Cierre", "hero": "Apertura"}


def _time(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")


class _Cards:
    """La ficha de cada foto."""

    def __init__(self, story: dict, assets: dict[str, dict], base: Path):
        self.assets, self.base = assets, base
        self.items = {it["id"]: it for it in story["items"]}
        self.rank = {i: k for ch in story["chapters"] for sc in ch["scenes"] for k, i in enumerate(sc["ranked"], 1)}

    def __call__(self, i: str, big: bool = False, extra: str = "") -> str:
        a, it = self.assets[i], self.items[i]
        geo = it.get("geo") or {}
        where = " · ".join(filter(None, (geo.get("area"), geo.get("landmark"))))
        where = where or (a.get("place") or {}).get("city", "")
        w, h = a.get("width") or 4, a.get("height") or 3
        work, thumb = rel_url(a["work"], self.base), rel_url(a["thumb"], self.base)
        return f"""<div class="card {it["status"]} {"big" if big else ""}" title="{escape(self._tip(a, it))}">
  <a class="ph" href="{escape(work)}" target="_blank" style="aspect-ratio:{w}/{h}">
    <img loading="lazy" src="{escape(thumb)}" alt="{escape(i)}"><div class="badges">{self._badges(a, it)}</div></a>
  <div class="m"><div class="row"><span>{escape(i)}</span><b>{it["score"]["total"]:.2f}</b></div>
  <div class="row mute"><span>{_time(a["taken_at"])}</span><span>{escape(extra)}</span></div>
  <div class="geo">{escape(where)}</div></div></div>"""

    def grid(self, ids: list[str]) -> str:
        return f'<div class="grid">{"".join(map(self, ids))}</div>'

    def _badges(self, a: dict, it: dict) -> str:
        status = it["status"]
        badges = [
            ("rank", f"#{self.rank[it['id']]}") if status == "selected" and it["id"] in self.rank else None,
            ("res", "reserva") if status == "reserve" else None,
            ("role", ROLE_ES[status]) if status in ROLE_ES else None,
            ("", SHOT_ES[it["shot"]]) if it.get("shot") else None,
            ("", "LIVE") if a["kind"] == "live" else None,
            ("", "secuencia") if it.get("sequence") else None,
            ("pin", "fijada") if it.get("override") == "pinned" else None,
        ]
        return "".join(f'<span class="{f"b {b[0]}".strip()}">{b[1]}</span>' for b in badges if b)

    @staticmethod
    def _tip(a: dict, it: dict) -> str:
        megapixels = (a.get("width", 0) * a.get("height", 0)) / 1e6
        reasons = "; ".join(r["label"] for r in it["reasons"]) if it["status"] == "discarded" else ""
        inferred = "GPS deducido" if it.get("gps_inferred") else ""
        return " · ".join(filter(None, (it["id"], a["image"], f"{megapixels:.0f} MP", reasons, inferred)))


def _scene_html(sc: dict, card: _Cards) -> str:
    others = [i for i in sc["members"] if card.items[i]["status"] == "candidate"]
    rest = f"<details><summary>{len(others)} candidatas más</summary>{card.grid(others)}</details>" if others else ""
    title = escape(sc["name"]) if not sc["generic"] else '<span class="mute">sin nombre propio</span>'
    tags = ""
    if kind := KIND_ES[sc["kind"]]:
        tags += f'<span class="tag kind">{kind}</span>'
    if sc["landmark"] and sc["landmark"] != sc["name"]:
        tags += f'<span class="tag">{escape(sc["landmark"])}</span>'
    if sc["places"] and sc["kind"] == "transit":
        tags += f'<span class="tag">{escape(" → ".join(sc["places"]))}</span>'
    count = f"{len(sc['selected'])} elegidas de {sc['n_candidates']} · {len(sc['reserves'])} reservas"
    return f"""<div class="scene"><h3>{sc["id"]} · {title} {tags}
  <span class="mute">{escape(sc["label"])} · {count}</span></h3>
  {card.grid(sc["selected"] + sc["reserves"] + sc["roles"])}{rest}</div>"""


def _chapter_html(index: int, ch: dict, card: _Cards) -> str:
    hero = card(ch["hero"], big=True, extra="apertura") if ch["hero"] else '<p class="mute">Sin foto de apertura</p>'
    flags = " · revisita" if ch["revisit"] else ""
    subs = "con subtítulos de barrio" if ch["show_scenes"] else "sin subtítulos (de corrido)"
    size = f"{ch['spreads']} pliegos · objetivo {ch['target']} fotos de {ch['n_candidates']} candidatas"
    return f"""<section class="chapter">
  <h2><span class="dot" style="background:{cycle_color(index)}"></span>{index + 1}. {escape(ch["name"])}\
<span class="mute">{escape(ch["dates"])}{flags}</span></h2>
  <div class="meta-line">{size} · {len(ch["scenes"])} escenas, {subs}
  {"· " + escape(ch["region"]) if ch["region"] else ""}</div>
  <div class="chapter-body"><div>{hero}</div><div>{"".join(_scene_html(sc, card) for sc in ch["scenes"])}</div></div>\
</section>"""


def _section(title: str, count: int, body: str) -> str:
    return f'<section class="section"><h2>{title} <span class="mute">{count}</span></h2>{body}</section>'


def _discarded_html(story: dict, card: _Cards) -> str:
    """Las descartadas, agrupadas por su motivo principal (ser duplicada, solo si no hay otro)."""
    discarded = [it for it in story["items"] if it["status"] == "discarded"]
    by_reason: dict[str, list[str]] = {}
    for it in discarded:
        main = next((r for r in it["reasons"] if r["code"] != "duplicate"), next(iter(it["reasons"]), None))
        by_reason.setdefault(main["label"] if main else "—", []).append(it["id"])
    groups = "".join(
        f"<details><summary>{escape(label)} · {len(ids)}</summary>{card.grid(ids)}</details>"
        for label, ids in sorted(by_reason.items(), key=lambda kv: -len(kv[1]))
    )
    return _section("Descartadas", len(discarded), groups)


def _subtitle(story: dict) -> str:
    trip = story["trip"]
    days = f"{trip['days']} {'día' if trip['days'] == 1 else 'días'}"
    parts = (trip["dates"] or "", days, ", ".join(trip["countries"]), story["folder"])
    return escape(" · ".join(parts)) + f" · generado {_time(story['created'])}"


def _chips(story: dict) -> str:
    st, budget = story["stats"], story["budget"]
    chips = (
        f"Fotos <b>{st['photos']}</b>",
        f"Candidatas <b>{st['candidates']}</b>",
        f"Elegidas <b>{st['selected']}</b>",
        f"Reservas <b>{st['reserves']}</b>",
        f"Páginas <b>{budget['pages']}</b> ({budget['spreads']} pliegos)",
        f"Capítulos <b>{st['chapters']}</b> · escenas <b>{st['scenes']}</b>",
        f"Fuera del viaje <b>{st['outliers']}</b>",
        f"Duplicados <b>{st['dup_groups']}</b> grupos",
        f"Nomenclátor <b>{story['geo']['entries']}</b> lugares",
    )
    return "\n    ".join(f'<span class="chip">{c}</span>' for c in chips)


def build_story_view(folder: Path | str) -> Path:
    fc = folder_cache(folder)
    story = read_json(fc / "story.json")
    assets = {a["id"]: a for a in read_json(fc / "assets.json")["assets"]}
    card = _Cards(story, assets, fc)
    roles = ((story["cover"], "portada"), (story["closer"], "cierre"))
    outliers = "".join(map(card, story["outliers"])) or '<span class="mute">Ninguna</span>'
    out = fc / "story.html"
    page = fill_page(
        "story",
        name=escape(story["name"]),
        title=escape(story["trip"]["title"]),
        subtitle=_subtitle(story),
        chips=_chips(story),
        route=route_svg(story, assets),
        roles="".join(card(i, big=True, extra=label) for i, label in roles if i),
        chapters="".join(_chapter_html(k, ch, card) for k, ch in enumerate(story["chapters"])),
        outliers=_section("Fuera del viaje", len(story["outliers"]), f'<div class="grid">{outliers}</div>'),
        discarded=_discarded_html(story, card),
    )
    out.write_text(page, encoding="utf-8", newline="\n")
    return out
