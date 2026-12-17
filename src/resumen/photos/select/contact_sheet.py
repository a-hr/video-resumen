"""Contact sheet HTML para evaluar la selección de un vistazo.

Fichero local (.cache/<carpeta>/contact_sheet.html) que referencia las miniaturas de
.cache/derived/ por ruta relativa. Las fotos no salen del equipo.
"""

from __future__ import annotations

import html
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from resumen.core.files import atomic_path
from resumen.core.html import read_asset, rel_url
from resumen.core.jsonio import read_json
from resumen.core.paths import folder_cache

COMPONENTS = [("aesthetic", "Estética"), ("technical", "Técnica"), ("people", "Personas"), ("motion", "Movimiento")]
SCENE_ES = {
    "landscape": "paisaje",
    "sea": "mar",
    "sunset": "atardecer",
    "city": "ciudad",
    "group": "grupo",
    "selfie": "selfie",
    "portrait": "retrato",
    "food": "comida",
    "detail": "detalle",
    "night": "noche",
}


e = html.escape


def _time(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")


def _badges(a: dict, it: dict) -> str:
    badges = []
    if it.get("position") is not None:
        badges.append(f'<span class="b pos">#{it["position"] + 1}</span>')
    if it.get("role") in ("opener", "closer"):
        badges.append(f'<span class="b role">{"Apertura" if it["role"] == "opener" else "Cierre"}</span>')
    if a["kind"] == "live":
        badges.append('<span class="b">LIVE</span>')
    if it["score"].get("faces"):
        badges.append(f'<span class="b">☺ {it["score"]["faces"]}</span>')
    if a.get("undated"):
        badges.append('<span class="b">sin EXIF</span>')
    if it.get("override") == "pinned":
        badges.append('<span class="b pin">Fijada</span>')
    if it.get("override") == "excluded":
        badges.append('<span class="b exc">Excluida</span>')
    return "".join(badges)


def _face_boxes(faces: list[list[float]]) -> str:
    return "".join(
        f'<span class="face" style="left:{x * 100:.1f}%;top:{y * 100:.1f}%;'
        f'width:{w * 100:.1f}%;height:{h * 100:.1f}%"></span>'
        for x, y, w, h, *_ in faces
    )


class _Sheet:
    """Las fotos de la carpeta, lo que dice la selección de cada una y cómo se pinta su tarjeta."""

    def __init__(self, folder: Path | str):
        self.dir = folder_cache(folder)
        self.assets = {a["id"]: a for a in read_json(self.dir / "assets.json")["assets"]}
        self.feats = read_json(self.dir / "analysis.json")["features"]
        self.sel = read_json(self.dir / "selection.json")
        self.items = {it["id"]: it for it in self.sel["items"]}

    def card(self, i: str, cls: str = "", show_reason: bool = True) -> str:
        a, it = self.assets[i], self.items[i]
        s = it["score"]
        bars = "".join(
            f'<span>{label}</span><span class="bar"><i style="width:{s[k] * 100:.0f}%"></i></span>'
            f"<span>{s[k]:.2f}</span>"
            for k, label in COMPONENTS
        )
        top_scenes = sorted(it["scene"].items(), key=lambda kv: -kv[1])[:2]
        tags = " · ".join(f"{SCENE_ES.get(k, k)} {v:.0%}" for k, v in top_scenes)
        moment = f" · M{it['moment'] + 1}" if it.get("moment") is not None else ""
        reasons = "".join(
            f'<div class="reason">{e(r["label"])}<small>{e(r["detail"])}</small></div>'
            for r in (it["reasons"] if show_reason else [])
        )
        place = (a.get("place") or {}).get("city", "")
        title = e(f"{i} · {a['image']} · {place} · CLIP captura {it['junk_prob']:.0%}")
        return f"""
<div class="card {cls}" title="{title}">
  <a class="ph" href="{rel_url(a["work"], self.dir)}" target="_blank" style="aspect-ratio:{a["width"]}/{a["height"]}">
    <img loading="lazy" src="{rel_url(a["thumb"], self.dir)}" alt="{e(i)}">{_face_boxes(self.feats[i].get("faces", []))}
    <div class="badges">{_badges(a, it)}</div>
  </a>
  <div class="meta">
    <div class="row"><span>{e(i)}</span><span class="total">{s["total"]:.2f}</span></div>
    <div class="row mute"><span>{_time(a["taken_at"])}{moment}</span><span>{e(place)}</span></div>
    <div class="bars">{bars}</div>
    <div class="tags">{e(tags)}</div>
    {reasons}
  </div>
</div>"""

    def _other_reasons(self, i: str) -> list[dict]:
        """Motivos de descarte aparte de ser un duplicado (que ya se ve por el grupo)."""
        return [r for r in self.items[i]["reasons"] if r["code"] != "duplicate"]

    def duplicates(self) -> str:
        out = []
        for g in self.sel["dup_groups"]:
            cards = "".join(
                self.card(m, "kept", show_reason=False)
                if m == g["kept"]
                else self.card(m, "loser", show_reason=bool(self._other_reasons(m)))
                for m in g["members"]
            )
            kept = f"se queda <b>{e(g['kept'])}</b>" if g["kept"] else "ninguna válida"
            out.append(
                f'<div class="group"><h3>Grupo {g["id"]} · {len(g["members"])} fotos · {kept}</h3>'
                f'<div class="strip">{cards}</div></div>'
            )
        return "".join(out)

    def discarded(self) -> str:
        by_reason: dict[str, list[str]] = defaultdict(list)
        for i, it in self.items.items():
            if it["status"] == "discarded" and (others := self._other_reasons(i)):
                by_reason[others[0]["label"]].append(i)
        return "".join(
            f'<h2>{e(label)} <small>{len(ids)}</small></h2><div class="grid small">'
            + "".join(self.card(i) for i in ids)
            + "</div>"
            for label, ids in sorted(by_reason.items())
        )

    def moments(self) -> str:
        return "".join(
            f'<div class="moment"><b>M{m["id"] + 1} · {m["quota"]} de {m["n_candidates"]}</b>{e(m["label"])}</div>'
            for m in self.sel["moments"]
        )

    def page(self) -> str:
        sel, st = self.sel, self.sel["stats"]
        selected = "".join(self.card(i, "selected") for i in sel["selected"])
        cands = [it for it in sel["items"] if it["status"] == "candidate"]
        cands.sort(key=lambda it: -it["score"]["total"])
        candidates = "".join(self.card(it["id"]) for it in cands)
        disc = " · ".join(f"{k} {v}" for k, v in st["discarded_by"].items()) or "ninguno"
        weights = " · ".join(f"{k} {v}" for k, v in sel["weights"].items())
        warning = f'<div class="warn">⚠ {e(sel["warning"])}</div>' if sel.get("warning") else ""
        css = read_asset(__package__, "contact_sheet.css")
        return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Selección · {e(sel["name"])}</title><style>
{css}</style></head>
<body class="faces">
<header>
  <h1>{e(sel["name"])}</h1>
  <div class="mute">{e(sel["folder"])} · generado {_time(sel["created"])} · \
scorer {e(sel["scorer"])} ({e(weights)})</div>
  <div class="chips">
    <span class="chip">Fotos <b>{st["photos"]}</b></span>
    <span class="chip">Candidatas <b>{st["candidates"]}</b></span>
    <span class="chip">Seleccionadas <b>{st["selected"]}</b> / {sel["n_requested"]}</span>
    <span class="chip">Grupos de duplicados <b>{st["dup_groups"]}</b></span>
    <span class="chip">Descartes: {e(disc)}</span>
  </div>
  <label class="controls"><input type="checkbox" checked \
onchange="document.body.classList.toggle('faces', this.checked)"> Mostrar caras detectadas</label>
</header>
{warning}
<h2>Momentos <small>{len(sel["moments"])} · cupo de planos / candidatas</small></h2>
<div class="moments">{self.moments()}</div>
<h2>Seleccionadas <small>orden del vídeo</small></h2>
<div class="grid">{selected}</div>
<h2>Candidatas no elegidas <small>{len(cands)} · por puntuación</small></h2>
<div class="grid small">{candidates}</div>
<h2>Grupos de duplicados <small>{len(sel["dup_groups"])} · borde morado = la que se queda</small></h2>
{self.duplicates()}
{self.discarded()}
<footer>Pasa el ratón por una foto para ver su ruta; clic para abrir la versión de trabajo.</footer>
</body></html>"""


def build_contact_sheet(folder: Path | str) -> Path:
    sheet = _Sheet(folder)
    out = sheet.dir / "contact_sheet.html"
    with atomic_path(out) as tmp:
        tmp.write_text(sheet.page(), encoding="utf-8")
    return out
