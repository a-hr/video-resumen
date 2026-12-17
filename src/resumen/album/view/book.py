"""Vista HTML del álbum maquetado (album.json): pliegos a escala real con fotos, textos y mapas.

Fichero local (.cache/<carpeta>/album.html) para revisar la maqueta antes de imprimir. Cada
pliego se dibuja en milímetros reales: la variable CSS `--mm` (px por mm) fija la escala y el
zoom solo la cambia, así que las proporciones son siempre las del libro. Los recortes se ven
tal como saldrán, los textos con las fuentes del libro y los mapas como SVG con la misma
geometría que irá al PDF. Encima, guías conmutables (corte, sangrado, zona segura, pliegue,
retícula, cajas) y marcas de ppp bajos y avisos.

Las imágenes son los derivados de `.cache/derived/` por ruta relativa y las fuentes se copian a
`.cache/fonts/`: `cache-static` solo sirve `.cache/`, y nada sale del equipo.

El orden de `elements` en cada pliego es el orden de pintado (lo último, encima), igual que en
el PDF.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from resumen.album.checks import check_album, spec_of
from resumen.album.geometry.spec import BookSpec
from resumen.album.models import Album, PhotoElement
from resumen.core.html import css_number, format_when, read_asset
from resumen.core.text import fmt_decimal

from .elements import ViewContext
from .fonts import default_fonts_dir, font_faces, install_fonts
from .spreads import chapter_names, cover_html, spread_html
from .template import fill_page

DEFAULT_MM_PX = 2.0  # 2 px/mm: un pliego de 2 × 300 mm ≈ 1200 px de ancho
# Guías conmutables: (clase en <body>, etiqueta, activa por defecto)
GUIDES = [
    ("g-trim", "Corte", True),
    ("g-bleed", "Sangrado", True),
    ("g-safe", "Zona segura", False),
    ("g-fold", "Pliegue", False),
    ("g-grid", "Retícula", False),
    ("g-boxes", "Cajas", False),
    ("g-marks", "Marcas", True),
    ("only-warn", "Solo con avisos", False),
]


def _chip(content: str, cls: str | None = None, title: str = "") -> str:
    tip = f' title="{escape(title)}"' if title else ""
    return f'<span class="{"chip" if cls is None else f"chip {cls}"}"{tip}>{content}</span>'


def _chips(album: Album, ctx: ViewContext, n_warn: int) -> str:
    f = album.format
    photos = [el for sp in album.spreads for el in sp.elements if isinstance(el, PhotoElement)]
    below_min = sum(el.dpi < f.dpi_min for el in photos)
    below_target = sum(el.dpi < f.dpi_target for el in photos)  # incluye las que no llegan al mínimo
    kept = sum(el.kept for el in photos) / len(photos) if photos else 0.0
    worst = min(photos, key=lambda el: (el.dpi, el.photo_id), default=None)
    chips = [
        _chip(f"Páginas <b>{album.pages}</b> ({len(album.spreads)} pliegos)"),
        _chip(f"Fotos <b>{len(photos)}</b>"),
        _chip(f"Visible <b>{100 * kept:.0f} %</b>", title="Fracción media de cada foto que se ve tras el recorte"),
    ]
    if worst:
        chips.append(_chip(f"ppp mínimos <b>{worst.dpi:.0f}</b>", ctx.dpi_class(worst.dpi), worst.photo_id))
    chips += [
        _chip(f"Bajo {f.dpi_min} ppp <b>{below_min}</b>", "bad" if below_min else ""),
        _chip(f"Bajo {f.dpi_target} ppp <b>{below_target}</b>", "low" if below_target else ""),
        _chip(f"Coste <b>{fmt_decimal(sum(sp.cost for sp in album.spreads), 2)}</b>"),
        _chip(f"Pliegos con avisos <b>{n_warn}</b>", "low" if n_warn else ""),
        _chip('Textos que no caben <b id="n-over">…</b>', title="Medido en el navegador con las fuentes del libro"),
    ]
    chips += [_chip(f"{escape(k)} <b>{fmt_decimal(v, 2)} s</b>", "mute") for k, v in sorted(album.timings.items())]
    return "".join(chips)


def _notes(title: str, items: list[str], opened: bool = False) -> str:
    """Lista plegable (`items`, ya en HTML); nada si está vacía."""
    if not items:
        return ""
    body = "".join(f"<li>{it}</li>" for it in items)
    return f'<details class="notes"{" open" if opened else ""}><summary>{title}</summary><ul>{body}</ul></details>'


def _header(album: Album, ctx: ViewContext, n_warn: int, notes: list[str]) -> str:
    f = album.format
    stats = [
        f"{escape(k)}: <b>{escape(fmt_decimal(v, 3) if isinstance(v, float) else str(v))}</b>"
        for k, v in sorted(album.stats.items())
        if isinstance(v, (int, float, str)) and not isinstance(v, bool)
    ]
    sizes = (
        f"{f.name} · {fmt_decimal(f.width_mm, 0)}×{fmt_decimal(f.height_mm, 0)} mm · "
        f"sangrado {fmt_decimal(f.bleed_mm, 0)} · seguridad {fmt_decimal(f.safe_mm, 0)} · "
        f"pliegue ±{fmt_decimal(f.fold_mm, 0)} · medianil {fmt_decimal(f.gutter_mm, 1)} mm"
    )
    when = f"generado {format_when(album.created)}"
    subtitle = " · ".join(filter(None, (album.dates, album.folder, sizes, when)))
    return f"""<header>
  <h1>{escape(album.title)}</h1>
  <div class="sub">{escape(subtitle)}</div>
  <div class="chips">{_chips(album, ctx, n_warn)}</div>\
{_notes(f"Avisos del libro · {len(notes)}", [escape(w) for w in notes], opened=True)}\
{_notes("Estadísticas de la maqueta", stats)}
</header>"""


def _toolbar() -> str:
    boxes = "".join(
        f'<label><input type="checkbox" data-g="{g}"{" checked" if on else ""}>{label}</label>'
        for g, label, on in GUIDES
    )
    return (
        f'<div class="bar">{boxes}<span class="sep"></span>'
        f'<label title="Píxeles por milímetro">Zoom <input id="zoom" type="range" min="0.5" max="8" step="0.25" '
        f'value="{css_number(DEFAULT_MM_PX)}"></label><span class="zv" id="zoomv"></span>'
        f'<button id="fit" type="button" title="Que el pliego ocupe el ancho de la ventana">Ajustar</button>'
        f'<button id="real" type="button" title="1 mm del libro = 1 mm de pantalla (aprox.)">Tamaño real</button></div>'
    )


def _legend(spec: BookSpec) -> str:
    def line(color: str, what: str) -> str:
        return f'<span class="sw" style="background:var(--{color})"></span>{what} · '

    return (
        line("trimc", "corte")
        + line("safec", "zona segura (textos y caras)")
        + line("foldc", f"pliegue ±{fmt_decimal(spec.fold, 0)} mm")
        + line("gridc", f"retícula {spec.columns}×{spec.rows}")
        + line("boxc", "cajas de texto y mapas")
        + f"lo atenuado alrededor es el sangrado ({fmt_decimal(spec.bleed, 0)} mm) que se corta. "
        f'Marcas: <span class="b bad">ppp</span> bajo {spec.dpi_min}, '
        f'<span class="b low">ppp</span> bajo {spec.dpi_target}, <span class="b warn">⚠</span> avisos, '
        f'<span class="b role">héroe</span> papel de la foto, <span class="b sc" style="--c:#555">1.2</span> escena. '
        f"Pasa el ratón por una foto para ver su recorte y ppp; clic para abrirla."
    )


def render_album_view(album: dict | Album, out: Path, *, fonts_dir: Path | None = None) -> str:
    """HTML completo de la vista (sin escribirlo; sí copia las fuentes). Ver `write_album_view`."""
    doc = album if isinstance(album, Album) else Album.model_validate(album)
    base = Path(out).resolve().parent
    fonts_dir = Path(fonts_dir).resolve() if fonts_dir is not None else default_fonts_dir(base)
    fonts = install_fonts(doc.style.fonts, fonts_dir, base)
    spec = spec_of(doc)
    ctx = ViewContext(doc, spec, fonts, base)
    chapters = chapter_names(doc)
    spreads = [spread_html(sp, ctx, chapters) for sp in doc.spreads]
    missing_fonts = [
        f"No encuentro la fuente «{f.key}» ({f.path}): se usa una del sistema"
        for f in doc.style.fonts
        if fonts[f.key].url is None
    ]
    notes = [*doc.warnings, *check_album(doc, spec), *missing_fonts]
    return fill_page(
        "book",
        name=escape(doc.name),
        fonts=font_faces(fonts),
        js=read_asset(__package__, "book.js"),
        spread_mm=css_number(2 * spec.width + 2 * spec.bleed),
        mm_px=css_number(DEFAULT_MM_PX),
        guides=" ".join(g for g, _, on in GUIDES if on),
        header=_header(doc, ctx, sum(bool(n) for _, _, n in spreads), notes),
        toolbar=_toolbar(),
        links="".join(link for _, link, _ in spreads),
        dims=f"--W:{css_number(spec.width)};--H:{css_number(spec.height)};--b:{css_number(spec.bleed)};"
        f"--paper:{ctx.paper}",
        cover=cover_html(doc, ctx),
        spreads="".join(section for section, _, _ in spreads),
        legend=_legend(spec),
    )


def write_album_view(album: dict | Album, out: Path, *, fonts_dir: Path | None = None) -> Path:
    """Escribe la vista HTML de un album.json (`Album.model_dump(by_alias=True)`) en `out`.

    Las rutas a imágenes y fuentes son relativas a la carpeta de `out`. Las fuentes del estilo
    se copian a `fonts_dir`: por defecto `.cache/fonts/` si `out` está dentro de `.cache/`
    (lo que sirve `cache-static`) y, si no, una carpeta `fonts/` junto al HTML.
    """
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_album_view(album, out, fonts_dir=fonts_dir), encoding="utf-8", newline="\n")
    return out
