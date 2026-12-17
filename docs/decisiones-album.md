# Álbum: decisiones y porqués

Lo que no se ve leyendo el código: qué se probó, qué se midió y por qué quedó así. Cómo funciona el álbum, paso a
paso: [album.md](album.md). Los valores concretos están en la sección `album` de [`config.yaml`](../config.yaml).

## Estructura y curación

- **Comparte con el vídeo** ingesta, análisis, `photos.select.evaluate` (filtros + puntuación +
  duplicados) y `load_inputs`; overrides propios en `.cache/<carpeta>/album_overrides.json`.
- **Nomenclátor:** `reverse_geocoder` solo da ciudades. Se descarga una vez el volcado de
  GeoNames del país (`<CC>.zip` + `alternatenames/<CC>.zip`, 1–15 MB; solo revela el país) y se
  guarda filtrado en `.cache/geo/<CC>-g3.npz` (subir `GEO_VERSION` lo vuelve a descargar). Sin
  red, solo ciudades. **Fama** = nº de nombres alternativos (Coliseo 86, Panteón 53, una fuente
  anónima 0): GeoNames no trae otra medida y esta funciona.
- **Nombre de zona:** lo más cercano entre barrios (PPLX) y núcleos pequeños (PPL) a ≤ 0,7 km;
  en Lisboa «Baixa»/«Chiado» (PPL) dicen más que la parroquia «Mártires» (PPLX). Las ciudades
  grandes (≥ 100 000 hab.) no cuentan como zona. Entradas con coordenadas redondeadas al minuto
  (≈7–13 % de GeoNames, ±1,8 km) cuentan 0,8 km más lejos.
- **Nombre de escena:** monumento famoso (peso 1, fama ≥ 10) con ≥ 30 % de las fotos a su
  alcance → monumento con ≥ 60 % → zona → monumento con ≥ 40 % → ciudad → pueblo. Cada foto vota
  por **todos** los famosos a su alcance (en el Foro, el Arco de Tito y los templos reparten; el
  Foro Romano los reúne). Plazas, puentes o parques famosos no titulan (el Rossio taparía la
  Baixa). Nunca el nombre del capítulo ni el de otra escena del capítulo (si se repite,
  la segunda busca otro); si no queda ninguno, `generic` (la maqueta no pondrá subtítulo).
- **Nombre de capítulo:** la ciudad grande (≥ 100 000 hab.) a ≤ 8 km del centro del tramo;
  si no hay, la ciudad de reverse_geocoder. Así un capítulo de Roma no sale «Vatican City»
  por tener fotos cerca del Vaticano.
- **Español:** monumentos siempre que exista (Coliseo, Castillo Sant'Angelo; entre varios, el
  que más se parece al principal); si no, el del idioma local (`LOCAL_LANG`), no el inglés que
  GeoNames suele usar («Spanish Steps» → «Scalinata di Piazza di Spagna»). Poblaciones, si son
  grandes o conocidas (Venecia, Mantua) y el nombre no solo añade palabras («Ciudad de Siena»
  no). Barrios, en su idioma. reverse_geocoder da «Mantova»: se reconoce por los alternativos.
- **Capítulos:** tramos por distancia a la mediana del tramo (`chapter_merge_km` 15). Tramo con
  < 12 candidatas → escena del vecino: excursión si está a < 60 km, «En ruta» si no.
- **Páginas:** 2,4 × √candidatas (24–80, par); primera página derecha y última izquierda sueltas;
  1 pliego de inicio; pliegos por capítulo ∝ candidatas^0,7 (mín. 2: apertura + 1). Escenas por
  capítulo ≤ pliegos − 1 (se funden las de menor hueco): la profundidad depende del volumen.
- **Fotos por capítulo:** 1 (apertura) + (pliegos − 1) × 2 × 2,2. MMR por escena con bonificación
  a un tipo de plano nuevo (general/gente/detalle) + reservas ordenadas (50 %) para la maqueta.
- **Roles:** portada = mejor «héroe» (escena amplia, poca gente, ≥ 10 MP para ir a sangre);
  cierre = `pick_closer` del vídeo; apertura de cada capítulo = su mejor héroe. No se repiten.
- **Título:** el del vídeo (`auto_title`); con varios destinos, el nombre de la carpeta si el viaje no tiene uno propio.

## Maquetación

- **Geometría (`geometry/spec.py`):** mm, origen arriba-izquierda. Coordenadas de pliego: izquierda x∈[0,W],
  derecha [W,2W], lomo en W; el sangrado sale de ahí. Página 1 (derecha) y última (izquierda), sueltas.
  Retícula 12×12 con una sola medianil (5 mm); **las columnas se cuentan desde el lomo**, así cada
  maqueta se define una vez y se refleja en la página izquierda. Al cambiar de formato escalan
  márgenes, seguridad, pliegue y textos, no el sangrado. Solo `square30` y `square20`: en A4 la
  retícula 12×12 no da huecos verticales 3:4, y el 91 % de las fotos lo son.
- **Contrato `resumen.album/1`:** pliegos → elementos foto/texto/mapa en mm de pliego; `crop`
  normalizado sobre el original **orientado**; textos en pt; mapas en mm relativos a su caja.
  `templates` = [izquierda, derecha], o una sola si la maqueta es de pliego.
- **Maquetas (51):** 1–6 fotos por página, 3 de pliego y las especiales. Un bloque que no llena el
  alto va **centrado** (colgado arriba parecía que faltaba una foto) y no hay fotos «sello».
  `contain` = paspartú: el marco real es `fit_contain`, no el hueco. Rótulo de escena y pie van en
  franjas propias fuera de la caja de fotos.
- **Recorte:** ventana del aspecto del hueco; cortar una cara o meterla en el pliegue cuesta tanto
  que solo pasa si no hay otra salida; luego saliencia y tercios. `CropCache` ≈ 0,3 ms por recorte.
  Saliencia con la imagen rellenada en espejo antes de la FFT (`ai2`): sin eso inflaba los bordes.
- **Paginación:** programación dinámica por capítulo con estado (fotos consumidas, pliegos, densidad
  del pliego anterior, misma escena). Exacta sobre los candidatos podados (`page_options`,
  `spread_options`; con 12 sale el mismo coste que con 3); solo «familia repetida» es aproximada.
  Mantener juntas las escenas debe pesar más que el ritmo: con `w_rhythm` 0,8 partía escenas de 5.
  Saltar una reserva es gratis; una elegida, caro; una fijada, imposible.
- **Orquestación (`layout/pipeline.py`):** título → mapa general | portada → por capítulo, apertura (texto y
  mapa si hay ≥ 2 lugares con nombre | héroe) y cuerpo → cierre con colofón. `balance_spreads` mueve
  pliegos a quien puede llenarlos y quita los que nadie llena. Si hay más fijadas de las que caben,
  el libro sale igual y avisa de cuáles quedan fuera. `LayoutError` = datos imposibles (sin traza).
- **Textos:** Cormorant Garamond (variable, peso por defecto 300) y Montserrat. Rótulos y pies, al
  lado exterior; el pie no repite escena ni capítulo. Los días se cuentan por las fechas impresas, no
  por los que tienen fotos. Horas sin zona: se comparan por el reloj de cada foto.
  `place_aliases` vale también para monumentos que GeoNames solo da en otro idioma.
- **Viajes diminutos:** con el mínimo de 24 páginas, uno de unas 20 fotos va a una foto por página y
  parte escenas. Es lo esperado: el mínimo es de imprenta.
- **Medido:** viaje de unas 600 fotos (unas 70 elegidas, unas 40 páginas): maqueta 0,8 s, recorte medio 2 %, mínimo
  335 ppp, ninguna cara cortada ni en el pliegue.

## Edición en la web

- **`album_overrides.json` = documento de restricciones** (`edits/document.py`): el libro se rehace siempre
  desde él. Deshacer = `PUT` del documento anterior, así que ninguna operación necesita inversa.
  Si el resultado no se puede montar, se restaura el anterior y se responde 400.
- **Automático → manual:** la primera edición de fotos congela el libro tal como se ve (`selection`
  exacta, sin reservas; papeles; **todos** los pliegos en `spreads`). Sin eso, quitar una foto
  recolocaba 5–7 pliegos; así cambia solo el suyo (poner una portada, hasta 4). Tras cada montaje,
  `sync_book` guarda lo que ha salido. Textos y encuadres no pasan a manual.
- **`pinned`** = pliego fijado a propósito: sobrevive a «Recolocar» y al cambio de páginas y es el
  último que se suelta si no caben las fotos (con aviso). Recolocar conserva el nº de páginas.
- **Claves por foto,** no por índice (`chapter:<foto>`, `scene:<foto>`, `caption:<foto>`): los números
  de capítulo y escena cambian al editar. Texto vacío oculta rótulo o pie; en un título, vuelve el auto.
- **Encuadre a mano** = centro + zoom (no rectángulo): sigue valiendo si la foto cambia de hueco. Se
  aplica al final, sin influir en la maqueta. La web calcula la misma ventana que `CropCache.manual`.
- **«Otra maqueta»:** `alternatives` = la misma búsqueda sobre un solo pliego, ordenada por coste.
  Las descartadas usan la escena de su rato (`home_scenes`); sin ella, acababan solas en una página.
- **Cambiar una foto por otra** solo dentro del capítulo: el álbum va en orden.
- **Web:** `SpreadView` dibuja `album.json` en mm (variable CSS `--mm`) con las fuentes del libro. Las
  ediciones van en fila; los toques de la rejilla se agrupan 600 ms en un `include`. Por debajo de
  1280 px el panel es una hoja inferior.
- **Probar sin tocar el álbum real:** los tests de la API copian la caché de una carpeta y parchean
  `paths.CACHE`; hacer lo mismo para pruebas a mano.
- **Medido:** una edición tarda 0,9 s de media en un viaje de unas 600 fotos (máx. 1,3) y 0,1–0,3 s en los pequeños.

## PDF de imprenta

- **Una página de PDF por página del libro:** 306×306 mm (MediaBox = BleedBox) con TrimBox de 300×300. Una
  foto a doble página se dibuja en las dos y asoma 3 mm al otro lado del lomo. Salida en sRGB.
- **Fotos desde el original,** no desde el derivado de 2560: recorte → sRGB → 300 ppp, nunca ampliar →
  enfoque suave → JPEG 92 4:4:4. Cacheadas por hash en `.cache/<carpeta>/album_print/` (se podan).
- **Fuentes:** ReportLab no sabe de variables; `static_font` saca con fontTools la instancia de cada peso
  (`.cache/fonts/static/`) con nombre propio, para que el PDF no confunda dos pesos. El interletraje sale de
  HarfBuzz (`uharfbuzz`), partiendo la línea en trozos. `charSpace` persiste entre textos: ponerlo siempre.
- **Cubierta en PDF aparte:** solo el frente, o contra + lomo + frente (`--wrap`). El lomo se estima por
  páginas, pero depende de la imprenta: con el suyo, `--spine`.
- **Comprobaciones:** error = no mandar (falta sangrado, tamaño mal, letras sin incrustar); aviso = mirar (ppp
  bajos, caras cortadas, pocas páginas). El PDF se relee con pypdfium2, no se da por bueno.
- **`print.json`** guarda el hash del álbum (sin fechas ni tiempos): así la web sabe si el PDF es viejo.
  La descarga solo sirve los ficheros que nombra.
- **Procesos:** las fotos van en un ProcessPool con *spawn*: un script que llame a `run_render` necesita
  `if __name__ == "__main__":`.
- **Medido:** libro de unas 40 páginas y 70 fotos: 19 s la primera vez, 0,5 s con las fotos en caché, 96 MB.
  Contra el derivado: diferencia media de color ≤ 1,3/255 y desplazamiento ≤ 0,21 mm.

## Estilos, costa y Live Photos

- **Estilos** (`album.styles`): cada uno repite la forma de `album` y solo trae lo que cambia (`styles.ALLOWED`:
  nada que decida qué fotos entran). Se guarda en `Edits.style`; «Empezar de cero» no lo quita. Siempre
  `styled(acfg, nombre)`, también en la cubierta. Clásico = la base tal cual. Minimal: Montserrat, márgenes
  amplios y ninguna foto a sangre (`mat_bias` negativo en las especiales, `w_bleed` en las interiores).
- **Costa:** Natural Earth 1:10 M (tierra + islas menores, 3,6 MB, una vez; la petición no dice nada del viaje) →
  `.cache/geo/land-*.npz`. Tiene ≈1 km de detalle: solo se dibuja por debajo de `coast_max_mm_per_km`
  (viajes de ≳ 80 km) y si hay mar a la vista. Los anillos llenan la página con su sangrado, así que se salen del `rect` del mapa: cada motor recorta a la página. Sin red, sin costa.
- **Live Photos, solo a mano:** en un viaje real con unas 300, el «movimiento» era casi siempre de la cámara, y las movidas
  no tenían un fotograma más nítido. `Edits.frames[foto]`: [t] = ese fotograma; cuatro = secuencia 2×2 en el
  hueco de la foto, que se aplica al final (como el encuadre) y no mueve nada más. El fotograma suelto sí
  puede mover la maqueta (menos ppp): por eso pasa a manual. Todo lo que dibuja una foto usa `PhotoElement.pieces()`.
  Un fotograma son 1308×1744 px: a más de ≈16 cm de ancho baja de 200 ppp y se avisa.
- **Color entre páginas enfrentadas:** `w_color` 0,6 y umbral 16 (antes 0,3 y 22): de 5 a 3 pliegos con ΔE > 22
  de unos 40, con el resto del coste igual (+0,5 %). Ordenando por croma salen casi los mismos peores pares.
- **Libros de una versión anterior:** `refresh_old` los rehace al abrirlos (con sus ediciones). Si el contrato gana
  un campo que la web necesita, ampliar ahí la condición. También rehace los que cuentan con fotos que ya no están.
- **Medido con unas 1200 fotos**: 72 páginas, estructura + maqueta ≈ 2,5 s y editar 1,6 s (antes 2,6).
  Duplicados vectorizado (×30) y `album_features.json` no se rehace si no cambia nada de lo que entra (`made_from`).

## Giros en el encuadre

- **`ManualCrop`** suma a centro y zoom: `angle` (sobre el centro), `yaw`/`pitch` (inclinar sobre el eje vertical u
  horizontal, ±30°, con perspectiva de cámara) y `flip_x`/`flip_y`. Sin giros todo sigue igual (mismo `crop`,
  mismos JPEG en caché); con alguno, el contrato trae `quad`: las 4 esquinas del hueco sobre la foto, que manda
  sobre `crop` (su caja). Todo lo que dibuje o mida una foto tiene que mirar `quad` primero.
- **Nunca hay esquinas vacías:** zoom 1 = el mayor hueco que cabe en la foto con esos giros. Las esquinas solo dependen
  de los ángulos y la escala, no del centro: se busca la escala por bisección y luego se acota el centro.
- **`album/geometry/framing.py` y `frontend/src/album/lib/framing.ts` son la misma cuenta** (medido:
  diferencia 1e-15 en 300 casos). Cambiar las dos a la vez.
- El PDF transforma al doble de tamaño y reduce (la interpolación de PIL no filtra). `quad_aspect` recupera el aspecto
  del hueco deshaciendo la inclinación: así la comprobación de «recorte deformado» vale también para las giradas.

## Plano de la ciudad tras la ruta

- **Dónde:** aperturas de capítulo y, en viajes de un solo destino, el mapa del principio (sus paradas son escenas). El mapa
  general de varios destinos sigue con la costa de Natural Earth.
- **Datos:** teselas vectoriales de OpenFreeMap (esquema OpenMapTiles, sin clave), solo los cuadros de la zona y una vez;
  filtradas en `.cache/geo/tiles/` (subir `TILE_VERSION` si cambia lo que se guarda). El servicio ve qué zona se pide:
  se aceptó a propósito. Nunca fotos, nombres ni puntos. Lector de MVT propio, sin dependencias. El crédito del
  colofón lo exige la licencia (ODbL) y solo sale si hay plano.
- **Sin red o demasiados cuadros:** `base` = null y el mapa de siempre; no se reintenta en 10 min (`maps.city_retry_s`) para no frenar
  las ediciones. `tests/conftest.py` corta la red de las teselas en todos los tests.
- **Fuera de album.json:** la geometría (hasta 1 MB por ciudad) va en `.cache/<carpeta>/album_maps/<hash>.json` (PDF) y
  `.svg` (web y HTML); `MapElement.base` los nombra. Mismo hash = no se recalcula ni se vuelve a descargar.
- **Dibujo:** suelo, verde, agua y calles en blanco, con su ancho real a esa escala (mín. 0,12 mm). Relleno «distinto de cero»,
  no par-impar: los cuadros se solapan un poco y saldrían costuras. Las peatonales vienen como `path`, pero son las calles
  de un casco histórico: cuentan como `minor`; el resto de caminos, solo de cerca (`paths_from_mm_per_km`).
- **Estilos:** Clásico, a sangre y en tonos cálidos; Minimal, dentro de los márgenes y en grises (`maps.city`).
- **Medido:** la primera vez ≈2 s más (descarga y dibujo); una edición, 0,8 s, como antes.
