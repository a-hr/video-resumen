> **Documento histórico.** Es el encargo original del vídeo-resumen y no se actualiza: no lo uses como referencia. Lo vigente
> está en el [README](../../README.md), en [arquitectura.md](../arquitectura.md) y en
> [decisiones-video.md](../decisiones-video.md); el álbum, en [album.md](../album.md).

# Proyecto: generador automático de vídeo-resumen a partir de fotos (MVP)

## Qué quiero construir
Una web app local, en mi Mac (Apple Silicon). Le doy una carpeta con fotos y Live Photos de un viaje o de un evento, y ella:
- elige automáticamente las mejores;
- genera un vídeo-resumen montado al ritmo de una canción que sube el propio usuario.

Los casos de uso son un vídeo de vacaciones, una felicitación de cumpleaños, etc.

Es un MVP para comprobar que la selección y el montaje quedan bien. Prioriza dos cosas por encima de una arquitectura perfecta:
- que el resultado sea bonito;
- que el pipeline sea fácil de iterar.

Todo corre en local: ninguna foto sale de mi Mac.

## Datos de prueba
La carpeta actual es la raíz del proyecto. Ya contiene:
- `samples/`: una subcarpeta por viaje (p. ej. `samples/italia-2025/`). Las fotos están exportadas desde la app Fotos con «Exportar original sin modificar». Por eso hay:
  - fotos HEIC o JPEG (y quizá PNG, capturas de pantalla, etc.);
  - Live Photos como pares `IMG_1234.HEIC` + `IMG_1234.MOV`, con el mismo nombre base;
  - quizá algún vídeo normal (.MOV/.MP4). Queda fuera del alcance del MVP: basta con ignorarlos limpiamente.
- `music/`: varias canciones MP3/M4A mías, solo para las pruebas del MVP. En la app final la música la aporta el propio usuario (ver «Fuente de música»).

**NUNCA modifiques, muevas ni borres nada de `samples/` ni de `music/`.** Trabaja con copias y derivados en `.cache/`.

## Stack (decidido; propón cambios solo si hay un bloqueo real)
- **Backend:** Python 3.12 con `uv`, y FastAPI.
- **Imagen:** Pillow + pillow-heif, OpenCV, imagehash y open_clip (CLIP ViT-B/32, con aceleración MPS si está disponible y CPU si no). Caras con MediaPipe, u OpenCV si MediaPipe da problemas.
- **Audio:** librosa.
- **Vídeo:** FFmpeg (instalado con Homebrew), llamado vía subprocess. Nada de MoviePy.
- **Frontend:** Vite + React + TypeScript + Tailwind. La interfaz, en español.
- **Persistencia:** SQLite (o JSON) en `.cache/` para los resultados del análisis. La caché se invalida por ruta + mtime + tamaño.

Si alguna dependencia da guerra en Apple Silicon, dímelo y propón la alternativa en vez de dar vueltas.

## Arquitectura: pipeline en 4 etapas desacopladas
Cada etapa tiene su propia CLI y escribe un JSON que consume la siguiente. Así puedo probar y depurar cada una por separado.

1. **ingest** → `assets.json`: inventario de ficheros, emparejado de Live Photos, EXIF (fecha, orientación, GPS, cámara) y miniaturas.
2. **analyze + select** → `selection.json`: puntuaciones, grupos de duplicados, motivos de descarte y selección final.
3. **music + timeline** → `timeline.json`: beats, energía y lista de planos (fichero, inicio, duración, efecto, transición, texto).
4. **render** → `output/<carpeta>_<plantilla>_<formato>.mp4`.

`timeline.json` es el contrato central. En el futuro quiero poder cambiar el motor de render (p. ej. a Remotion) sin tocar el resto.

## Fuente de música
La música entra por una interfaz `MusicSource`, igual que la puntuación de fotos. El resto del pipeline solo recibe un fichero de audio con sus metadatos (título, duración y origen) y no sabe de dónde viene.

- **Implementa ahora dos fuentes:**
  - `LocalFolderSource`: lee de `music/`. Es la que usaré para probar en las fases 1–3.
  - `UserUploadSource`: el usuario sube su propia canción desde la web. **Es el modo principal de la app final.**
    - Formatos aceptados: MP3, M4A/AAC y WAV.
    - Valida formato y duración: rechaza audios de menos de ~15 s y limita o recorta los muy largos.
    - Guarda la canción subida en `.cache/uploads/`, solo para su montaje. No la expongas en ninguna URL pública ni la reutilices para otros usuarios.
    - Junto al selector de subida, muestra un aviso breve: el usuario debe tener derechos sobre la música que sube.
- **Deja preparadas, sin implementar, dos fuentes futuras**, para poder añadirlas sin tocar el timeline ni el render:
  - un catálogo con licencia vía API (tipo Epidemic Sound);
  - música generada por IA a partir de duración, tempo y ambiente.
- **Caché del análisis de beats:** por hash del contenido del audio, no por nombre de fichero. Si el usuario vuelve a subir la misma canción, no se reanaliza.

## Etapa 1: ingesta
- Leer los HEIC con pillow-heif y aplicar la orientación EXIF.
- Emparejar las Live Photos por nombre base. Si es fácil, verificarlo con el `ContentIdentifier` de los metadatos usando exiftool.
- Fecha: usar `DateTimeOriginal` del EXIF (con zona horaria si la hay). Si no existe, usar la fecha del fichero y marcar esa foto como «sin EXIF».
- Generar en `.cache/` dos versiones de cada foto:
  - una miniatura de ~512 px;
  - una versión de trabajo de ~2560 px en el lado largo.
- Detectar los MOV que vengan en HDR (HLG o Dolby Vision). En el render se convertirán a SDR BT.709 para que no salgan con colores lavados.

## Etapa 2: análisis y selección (lo más importante)

### Filtros duros (descartar, guardando el motivo)
- **Borrosas:** varianza del Laplaciano, con un umbral relativo a la propia carpeta (un percentil), no un valor absoluto.
- **Muy oscuras o quemadas:** por histograma.
- **Capturas de pantalla, documentos, tickets, menús y carteles:** combinar dos señales:
  - heurísticas (sin EXIF de cámara, formato PNG, proporciones de pantalla);
  - clasificación zero-shot con CLIP.

### Duplicados y ráfagas
- Agrupar las fotos casi iguales combinando:
  - hash perceptual;
  - similitud coseno de los embeddings de CLIP;
  - cercanía en el tiempo (p. ej. menos de 30 s entre ellas).
- Quedarse con la mejor foto de cada grupo.

### Puntuación
Un score combinado, con pesos configurables en `config.yaml`, a partir de:
- **Estética:** con CLIP. De momento, zero-shot con prompts positivos y negativos, o el LAION aesthetic predictor si es sencillo de integrar.
- **Calidad técnica:** nitidez, exposición y resolución.
- **Personas:** número y tamaño de las caras. Las fotos con gente suelen importar más en un resumen de viaje.
- **Movimiento:** una Live Photo con movimiento real (medido por la diferencia entre fotogramas del MOV) suma puntos.

Deja el sistema de puntuación detrás de una interfaz. Más adelante quiero añadir uno basado en un modelo de visión vía API, pero no lo implementes ahora.

### Selección
- El número de planos, N, lo decide la etapa de timeline según la canción y la duración objetivo. La selección recibe N como entrada.
- **Narrativa:** orden cronológico.
  - Agrupar las fotos en días o momentos del viaje (por tiempo, y por GPS si lo hay).
  - Repartir N entre esos momentos en proporción a cuántas fotos hay en cada uno, con un mínimo de 1 por momento.
- **Dentro de cada momento:** elegir con MMR (maximal marginal relevance) sobre los embeddings, para equilibrar calidad y variedad. Evitar dos planos muy parecidos seguidos.
- **Inicio y final:** abrir y cerrar con planos fuertes si los hay (un paisaje o «hero shot» al principio; una foto de grupo o un atardecer al final).
- **Overrides del usuario:** las fotos fijadas entran siempre y las excluidas no entran nunca.

### Herramienta de evaluación (imprescindible)
Un comando que genere, por cada carpeta, un HTML tipo contact sheet con:
- las fotos seleccionadas y las descartadas;
- el score de cada una con su desglose;
- el motivo de cada descarte;
- los grupos de duplicados.

Lo necesito para juzgar rápido si la selección es buena.

## Etapa 3: música y timeline
- **Análisis de la canción que llega por `MusicSource` (con librosa):** tempo, beats, downbeats aproximados (cada 4 beats) y curva de energía (RMS u onset strength).
- **Duración objetivo:** 30, 60 o 90 s, o «canción entera» (máximo ~3 min).
  - Elegir un punto de inicio de la canción que evite las intros largas.
  - Terminar en un downbeat, con un fade out de ~2 s.
- **Duración de cada plano:** un múltiplo de beats, apuntando a 1,5–3,5 s según la plantilla. Cortes más rápidos en las partes de más energía y planos más largos en las tranquilas.
- **Todos los cortes caen exactamente en un beat**, redondeado al fotograma (30 fps).
- **Live Photos:** usar su clip de movimiento (~1,5–3 s), preferiblemente en las zonas de más energía. En el MVP, sin su audio propio.
- **Textos:** título opcional sobre el primer plano (2–4 beats) y texto de cierre opcional.

## Etapa 4: render con FFmpeg
- **Formatos de salida:**
  - vertical 1080×1920 (stories);
  - horizontal 1920×1080.
  - En ambos: 30 fps, H.264 yuv420p, audio AAC y `+faststart`.
- **Fotos:** efecto Ken Burns suave (zoom de ~1,00 a 1,08 y paneo), determinista por semilla.
  - Si hay caras, encuadrar y panear hacia ellas.
  - Ojo: el filtro `zoompan` de FFmpeg da tirones si no se escala antes la imagen. Evita ese jitter.
- **Foto con orientación distinta a la del vídeo:** fondo con la misma foto desenfocada y oscurecida, y la foto centrada encima.
- **Transiciones:** cortes secos en el beat por defecto; algún fundido corto ocasional en la plantilla tranquila.
- **Montaje:** renderizar los segmentos en paralelo, concatenarlos y después mezclar el audio.
- **Textos:** con drawtext y una tipografía decente incluida en el repo (libre, p. ej. de Google Fonts).

## Plantillas (en la configuración, no hardcodeadas)
- **Vacaciones:**
  - ritmo alto, con cortes cada 2 beats en las partes intensas;
  - título automático con lugar y fechas, editable. El lugar sale del GPS mediante reverse geocoding offline a nivel ciudad (p. ej. `reverse_geocoder`).
- **Felicitación:**
  - ritmo más tranquilo (4 beats) y transiciones suaves;
  - texto personalizado al inicio («¡Feliz cumpleaños, X!») y al final.

## Web app (cuando el pipeline funcione por CLI)
1. **Elegir carpeta** de una lista con las subcarpetas de `samples/` y analizarla, con barra de progreso (SSE o polling).
2. **Rejilla de fotos** con tres grupos: seleccionadas, descartadas (con su motivo) y duplicados agrupados. Con un clic se puede excluir o fijar una foto.
3. **Ajustes:**
   - canción: subir una propia (en desarrollo, también elegir de `music/`), con preescucha y su duración detectada;
   - duración, formato, plantilla y textos.
4. **Generar** el vídeo, con progreso, y luego reproductor y botón de descarga.
5. **Vista de timeline de depuración:** la forma de onda con marcas de beat y los planos encima.

Regenerar tras cambiar ajustes u overrides NO debe volver a analizar las fotos: usa la caché. Si cambia la canción, se recalculan el timeline, N y la selección, pero no el análisis de las fotos.

## Forma de trabajar
- **Trabaja por fases y para al final de cada una.** Enséñame cómo probarla y espera mi OK antes de seguir.
  - **Fase 0:**
    1. Comprobar el entorno: ffmpeg, Python, uv y MPS.
    2. Hacer un inventario de `samples/`: número de ficheros por tipo, pares de Live Photo, % con fecha y con GPS en el EXIF, orientaciones y MOV en HDR.
    3. Resumírmelo antes de escribir el pipeline.
  - **Fase 1:** ingesta, análisis y selección por CLI, más el contact sheet.
  - **Fase 2:** música y timeline por CLI, más una visualización simple del timeline.
  - **Fase 3:** render por CLI, hasta tener el primer vídeo real.
  - **Fase 4:** web app, incluida la subida de canción por el usuario.
  - **Fase 5:** pulido (plantillas, textos, transiciones y rendimiento).
- **CLAUDE.md:** créalo con la estructura del proyecto, los comandos (setup, dev, tests y la CLI de cada etapa) y las decisiones tomadas. Mantenlo al día.
- **Tests unitarios** para todo lo determinista:
  - el emparejado de Live Photos;
  - el agrupado de duplicados;
  - el mapeo de beats a planos (cortes en el beat y duración total exacta);
  - el cálculo de N;
  - la validación de audios subidos.
- **Arranque:** un único comando para levantar todo en local (p. ej. `./dev.sh` o `make dev`).
- **Git:** desde el principio, con un commit por fase.
- **Rendimiento:** muestra progreso y tiempos en las tareas largas. Si analizar una carpeta de ~500 fotos tarda más de unos pocos minutos, optimiza (CLIP por lotes, caché).

## Criterios de aceptación del MVP
Con cualquiera de mis carpetas de `samples/`:
- Obtengo un vídeo vertical de 60 s sin intervención manual, en pocos minutos.
- No aparecen fotos borrosas, capturas ni duplicados evidentes.
- Los cortes caen en el beat (comprobable en la vista de timeline).
- Las Live Photos se ven en movimiento y los colores no salen lavados.
- Puedo excluir o fijar fotos, cambiar la canción o la plantilla, y regenerar en menos de un minuto.
- Están representados los distintos días y momentos del viaje, en orden.
- Puedo subir una canción mía desde la web y el montaje se ajusta a su ritmo y a su duración.

Empieza por la Fase 0.
