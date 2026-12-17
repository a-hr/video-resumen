"""PDF de imprenta del álbum: album.json → interior + cubierta (ReportLab, todo local).

- **Interior:** una página de PDF por página del libro (las imprentas no quieren pliegos), con
  sangrado (MediaBox = BleedBox) y el corte en el TrimBox. Una foto a doble página se coloca en
  las dos, cada una con su mitad.
- **Fotos** desde el **original**: recorte exacto → tamaño del hueco a `dpi_target` (nunca se
  amplía) → sRGB → enfoque suave de salida → JPEG. En paralelo (pocos procesos: un HEIC de 48 MP
  ocupa ≈150 MB abierto) y cacheadas en `.cache/<carpeta>/album_print/` por hash de lo que pide
  el hueco; se podan las que ya no usa el libro.
- **Textos** vectoriales con la fuente incrustada, en la línea base de `Typesetter.baseline` (igual
  que en la vista HTML). ReportLab no aplica interletraje: aquí se saca de HarfBuzz y se parte la
  línea donde hay un ajuste. Las fuentes variables se fijan al peso que pide el texto
  (`.cache/fonts/static/`), porque ReportLab solo usaría su peso por defecto.
- **Color:** todo sRGB, con el perfil declarado como intención de salida.
"""
