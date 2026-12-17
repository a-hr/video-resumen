# Vídeo: decisiones y porqués

Lo que no se ve leyendo el código: qué se probó, qué se midió y por qué quedó así. Los valores concretos están en
[`config.yaml`](../config.yaml). Cómo encajan las piezas: [arquitectura.md](arquitectura.md).

- **Caras con OpenCV YuNet**, no MediaPipe: mediapipe 1.x quitó `mp.solutions` y su
  BlazeFace short-range solo ve caras cercanas (<2 m).
- **Caché:** derivados nombrados por `file_key` (ruta + mtime + tamaño); features en SQLite
  por extractor y versión (`QUALITY_VERSION`, `FACES_VERSION`, `MOTION_VERSION`, modelo CLIP).
  Subir la versión de un extractor solo recalcula ese extractor. Los zero-shot de CLIP se
  recalculan siempre desde los embeddings (los de texto se cachean por prompt).
- **Borrosas:** métrica de re-blur de Crété-Roffet (mejor tesela con textura), no solo
  varianza del Laplaciano, que confunde «mucho cielo» con «borrosa». Se descarta si está en
  el peor percentil de la carpeta **y** supera la mediana en `min_excess`.
- **Capturas/documentos:** CLIP zero-shot + heurísticas. Si hay una cara ≥ 0,8 % del área,
  CLIP solo no basta (evita descartar «persona delante de un menú/cartel»).
- **Fotos accidentales** (hombro, brazo): CLIP «accidental» ≥ 0,9 y ninguna cara.
- **Sin fecha EXIF fiable:** fuera de la selección automática salvo que se fijen.
- **Movimiento Live:** flujo óptico Farnebäck; la cámara se modela con una afín (RANSAC) y se
  descuenta. Lo que queda (olas, gente, ramas) es el movimiento que puntúa.
- **Duplicados:** union-find con (tiempo < 30 s y coseno ≥ 0,88 o pHash ≤ 14) o
  (coseno ≥ 0,965 o pHash ≤ 6). Se queda la de mayor puntuación.
- **Reparto entre momentos:** ∝ candidatas^0,6 (`allocation_power`), mínimo 1 por momento.
  Con 1,0 sería proporcional estricto (lo que pedía el [encargo original](historico/especificacion-video.md)); 0,6
  evita que una sesión de poses acapare el vídeo.
- **Relleno:** primero fotos distintas (coseno < 0,88 con todo lo elegido) y no flojas
  (≥ 0,5 × mediana); luego parecidas pero no casi idénticas (< 0,94). Las flojas no rellenan:
  si faltan fotos, `selection.json` trae menos de N y un `warning` (la timeline alargará planos).
- **Apertura:** paisaje/mar/atardecer/ciudad con poca cara. **Cierre:** del último tercio
  del viaje, grupo/atardecer/selfie de varias personas; si no hay, la más fuerte del final.
- **Música:** entra solo por `MusicSource`; el resto ve un `AudioTrack` (fichero, título,
  duración, origen, hash). Decodificación siempre con ffmpeg (soundfile no lee AAC).
  Nombres de music/ en NFD (macOS): comparar en NFC. Subidas: copia en `.cache/uploads/
  <sha16>.<ext>` + `.json`; >8 min se recortan, <15 s o >30 min se rechazan.
- **Beats:** `beat_track` de librosa + rejilla regularizada y extendida a toda la canción;
  downbeats = fase (0–3) con más ataque y graves, cada 4 beats. A veces da medio tempo
  (≈ 89 en vez de 178): cortar en ese pulso sigue cayendo en beat.
- **Tramo:** empieza en el downbeat anterior al fin de la intro (energía sostenida ≥ 0,45)
  y acaba en el downbeat más cercano a la duración pedida; fundido de audio y vídeo de 2 s.
- **Planos:** k beats de `beats_options`; duración objetivo entre `shot_seconds` según la
  energía **normalizada dentro del tramo** (con la de toda la canción, una intro suave hacía
  que todo pareciera intenso). Leve preferencia por terminar en downbeat.
- **N y falta de fotos:** timeline calcula N → selección con N; si devuelve menos, se
  alargan los planos (`stretch`, tope 6 s) y se vuelve a elegir; acortar es el último recurso.
- **Live Photos:** dentro de su momento van a los planos de más energía; se usa el tramo del
  clip con más movimiento, cámara lenta hasta ×0,7 si el clip es corto, si no la foto fija.
- **Encuadre:** `cover` si al llenar el cuadro se conserva ≥ 60 % de la imagen; si no,
  `blur_pad` (foto entera sobre ella misma desenfocada). Ken Burns determinista por semilla
  + ruta de la foto: zoom 1,00–1,08 y paneo hacia las caras, sin salirse de la ventana de partida.
- **Títulos:** vacaciones = lugar (ciudad si ≥ 50 % de las fotos, si no región) + fechas en
  español; `place_aliases` traduce nombres de GeoNames (Lisbon → Lisboa).
- **Render (FFmpeg puro):** un segmento por plano a un intermedio casi sin pérdida
  (x264 ultrafast crf 10, .mkv), en paralelo y cacheado por hash de su spec en
  `.cache/<carpeta>/segments/` (se podan los que ya no usa la última timeline). Después un
  solo grafo une (concat o xfade centrado en el corte), pone drawtext y fundidos → x264
  `veryfast` crf 17; el audio se mezcla al final (AAC 192k) con `+faststart`.
  Tras cada concat/xfade: `settb=1/fps,setpts=N` (xfade exige bases de tiempo iguales).
  FFmpeg 9: `-filter_complex_script` ya no existe → `-/filter_complex <fichero>`.
- **Ken Burns sin tirones:** zoompan redondea la ventana a píxeles enteros. Se recorta R, se
  preescala ×3 (`render.prescale`) en RGB (gbrp, sin cuantizar el croma) y zoompan baja a la
  salida. Medido con ECC: ruido de 0,46 px a ×1, 0,23 a ×2, ≈0,15 a ×3, 0,11 a ×4.
  Por eso la timeline genera ventanas anidadas (la pequeña dentro de R a zoom 1).
- **Clips Live:** los MOV traen «clean aperture» y se decodifican más pequeños de lo que dice
  ffprobe (1308×1744 en vez de 1440×1920): los recortes se expresan con `iw`/`ih`, nunca en
  píxeles fijos. Color: zscale con los parámetros del clip (P3, rango completo, matriz 601)
  → RGB BT.709; HDR (HLG/PQ/Dolby Vision) → linear + tonemap hable → BT.709.
- **Color de salida:** todo se compone en RGB y se pasa a yuv420p con `out_color_matrix=bt709`,
  `out_range=tv`, y se etiqueta bt709/tv en el encoder.
- **Textos:** drawtext con `textfile=` (sin escapar nada), las fuentes de la plantilla, tamaño para
  que quepa en el 86 % del ancho, sombra suave y fundido de opacidad.
- **Web app:** todo lo pesado va en trabajos (`/api/jobs/{id}/events` por SSE, una
  instantánea cada 300 ms). Cambiar canción o ajustes llama a `POST …/timeline` (≈0,2 s:
  recalcula N y selección sin reanalizar); fijar/excluir llama a `POST …/overrides` con los
  ajustes actuales para que la selección respete la N de la canción. Los ajustes se guardan
  por carpeta en localStorage (comodidad del navegador; el servidor no los necesita).
- **Subidas:** `POST /api/music/upload` (multipart, límite al vuelo), valida y analiza; la
  preescucha va por `GET /api/music/audio?id=…` solo en localhost. Junto al selector se avisa
  de que hay que tener derechos sobre la música. `api.dev_local_music` ofrece también music/.
- **Seguridad local:** nombres de carpeta y de fichero validados y sin salir de las carpetas de
  los viajes, output/ o .cache/derived/; la API solo escucha en 127.0.0.1.
- El `Reporter` base guarda `on_event` como atributo: las subclases deben reasignarlo en
  `__init__` (si no, su método queda tapado).
- **Plantillas:** cada una define en config.yaml sus fuentes, subtítulo en
  versalitas, transiciones (`crossfade_beats`), apertura/cierre (`selection`: escenas y si
  la apertura prefiere o evita caras) y pesos de puntuación (`weights`). `run_select(…,
  template=)` las aplica sobre la config global. Felicitación: Pacifico, apertura con gente,
  personas al 40 %, fundidos de 1 beat en cambios de momento.
- **Posición de los textos:** la timeline elige la posición (center/upper/lower) para no tapar caras
  del plano (`text_position`). El render mide el texto con la fuente real (Pillow), lo parte
  en dos líneas si saldría pequeño, pone un velo degradado detrás (entrada extra que dura
  todo el vídeo con alfa solo en su intervalo) y entra con fundido y una subida del 2 %.
  Título automático: el nombre del viaje si el usuario se lo ha puesto; si no, el de la carpeta si
  coincide con una ciudad/región de las fotos;
  con título propio se mantienen las fechas automáticas salvo que se escriba un subtítulo.
- **Fondo desenfocado:** foto encima con esquinas redondeadas (alphamerge con
  máscara) y sombra suave; fondo a 1/10, gblur 4, más oscuro.
- **Ken Burns:** alterna acercar/alejar entre planos (75 %) para dar ritmo.
- **Rendimiento (medido):** un segmento es todo filtro (zoompan ≈90 ms/fotograma; codificar
  el intermedio no cuesta). El montaje está limitado por x264: `veryfast` + crf 17 ≈ calidad
  de `faster` + crf 18 en 2/3 del tiempo. VideoToolbox no compensa (casi igual de lento aquí
  y peor SSIM por MB). Sin Vulkan en el sistema no hay libplacebo/GPU. Render de 60 s ≈ 37 s.
- Parecido para MMR reescalado: `(coseno − 0,7) / 0,3` (coseno CLIP B/32 entre fotos
  distintas del mismo viaje ≈ 0,56–0,70; parecidas ≈ 0,87–0,91).

## Los datos: qué trae una carpeta de fotos del iPhone

- **Orientación:** pillow-heif aplica `irot/imir` del HEIC y deja el EXIF Orientation en 1.
  Llamar siempre a `ImageOps.exif_transpose` (no-op en HEIC, necesario en JPEG).
  Orientaciones 4/5 = selfies espejados de la cámara frontal (normales, no es un error).
- **Color:** todas las fotos son Display P3 (y traen gain map HDR de Apple). Al generar
  derivados: convertir P3 → sRGB con `ImageCms` e ignorar el gain map (salida SDR).
- **Clips Live Photo:** HEVC, transferencia BT.709 pero primarios P3 (`smpte432`), **rango
  completo** (`yuvj420p`), rotación -90 en metadatos y fps variables (30/29,97/60/120).
  En el render: normalizar a 30 fps, BT.709 rango limitado. Ninguno es HDR en las muestras;
  los Dolby Vision/HLG son vídeos sueltos (fuera de alcance), pero la detección HDR se mantiene.
- **Sin fecha EXIF:** su mtime es la fecha de exportación, no la real → no fiable.
- **Muchas ráfagas de selfies**: el agrupado de duplicados importa.
- Hay viajes de **un solo día**: los «momentos» deben salir de huecos de tiempo y GPS, no del día.
- Una carpeta con menos fotos buenas que planos (p. ej. 18 para N = 24) sale con aviso y menos planos.

## Entorno

- **FFmpeg:** el de Homebrew a secas no trae `drawtext` (freetype) ni `zscale` (zimg), que hacen falta para los
  textos y para pasar el HDR a SDR; `ffmpeg-full` sí, pero no entra en el PATH (*keg-only*). Por eso
  `core/tools.py` lo busca en su sitio antes de mirar el PATH.
- **OpenCV y mediapipe** chocan (los dos instalan `cv2/`): no añadir mediapipe.
- **Modelos:** CLIP ViT-B/32 se baja de Hugging Face la primera vez; con los pesos ya en disco se carga sin red.
  YuNet y la cabeza estética de LAION se verifican por sha256.
- Las medidas de tiempo de estos documentos son de un Mac M2 Pro (10 núcleos, 16 GB).
