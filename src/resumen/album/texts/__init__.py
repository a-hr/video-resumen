"""Textos del álbum: medidas tipográficas reales, ajuste y páginas de texto (casi puro).

Todo se mide con las fuentes de verdad (Pillow + FreeType, fuentes variables con su eje de
peso) para que lo que diga album.json quepa igual en la vista HTML y en el PDF:

- **Medida sin interletraje (kerning).** Los navegadores y el PDF sí lo aplican; sin él la medida es
  ≈1 % más ancha, así que el texto nunca se sale, y la maqueta no depende de qué motor lo dibuje.
- **Una sola escala.** Se mide una vez a 1000 px/em y se escala linealmente (sin hinting a ese
  tamaño la anchura es proporcional al cuerpo, el tracking también), así que el memo es por
  (texto, fuente, peso, tracking) y sirve para cualquier tamaño.
- **Modelo de línea de CSS.** Cada línea ocupa `size × line_height`; la tinta va centrada en
  ella (medio interlineado arriba y abajo, con el ascendente y descendente de la fuente). El
  renderizado del PDF debe usar `Typesetter.baseline` para coincidir con la vista HTML.
- **Saltos de línea decididos aquí.** El texto de un `TextElement` trae los saltos («\n») y
  ya en mayúsculas si el estilo lo pide; los motores no deben volver a partirlo.
- **Rectángulos ajustados.** Cada `TextElement` tiene de alto exactamente sus líneas y de ancho
  la columna disponible (para que la alineación la haga el motor). Su tinta, con acentos y
  descendentes, queda dentro de la caja de la maqueta y de la zona segura.

Las páginas de texto se componen en `layout.text_pages`.
"""
