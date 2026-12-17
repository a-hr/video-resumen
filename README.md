# Vídeo-resumen y álbum de fotos

Una app web **que corre entera en tu ordenador**. Le das una carpeta con las fotos de un viaje (también Live Photos
del iPhone) y hace dos cosas:

- **Vídeo-resumen:** elige las mejores fotos y las monta al ritmo de una canción, en vertical u horizontal.
- **Álbum impreso:** de 500–1000 fotos saca un libro de 30×30 cm maquetado —capítulos por ciudad, escenas por barrio,
  mapas, pies de foto— que puedes retocar en la web y exportar en un PDF listo para la imprenta.

Las fotos nunca salen del equipo. La interfaz está en español.

## Requisitos

| | |
|---|---|
| **Sistema** | macOS 14+ con Apple Silicon, Linux x86-64 o Windows 10/11. Los Mac con Intel no valen (PyTorch ya no los soporta). |
| **Memoria y disco** | 16 GB de RAM recomendados; unos 4 GB libres, más lo que ocupen tus fotos ya procesadas. |
| **Programas** | [uv](https://docs.astral.sh/uv/) (trae su propio Python), [Node](https://nodejs.org) 22.13+ o 24+, [FFmpeg](https://ffmpeg.org) 7 o posterior **con `drawtext` y `zscale`**, y [ExifTool](https://exiftool.org). |

> La app se ha desarrollado y probado en macOS con Apple Silicon. En Linux y Windows está preparada para funcionar y
> los tests corren en los tres sistemas, pero tiene menos rodaje: si algo falla, empieza por `uv run resumen doctor`.

## Instalación

**1. Los programas.**

macOS (con [Homebrew](https://brew.sh)):

```bash
brew install uv node ffmpeg-full exiftool
```

Windows (en PowerShell; después, abre una terminal nueva):

```powershell
winget install astral-sh.uv OpenJS.NodeJS.LTS Gyan.FFmpeg OliverBetz.ExifTool Microsoft.VCRedist.2015+.x64
```

Linux: los paquetes de FFmpeg de muchas distribuciones son antiguos. Lo más sencillo es [Homebrew](https://brew.sh), que
también funciona en Linux (`brew install uv node ffmpeg-full exiftool`). Si prefieres los de tu distribución,
comprueba que FFmpeg sea 7 o posterior.

**2. El proyecto.** Desde la carpeta en la que lo hayas clonado:

```bash
uv sync
```

```bash
uv run resumen doctor
```

`doctor` revisa que no falte nada y dice cómo instalar lo que falte.

**3. Arrancar.**

```bash
uv run resumen serve --open
```

La primera vez prepara la web y tarda un poco más. Se abre en <http://127.0.0.1:8000>; para parar, Ctrl+C.

**4. Tus fotos.** Pulsa «Añadir viaje», elige la carpeta que tiene sus fotos, esté donde esté, y ponle nombre: será el
título del vídeo y del álbum. La app no copia ni mueve nada: lee las fotos donde están y nunca las cambia ni las borra.

- Desde la app Fotos del Mac, usa **Archivo → Exportar → Exportar originales sin modificar**: así se conservan la
  fecha, el lugar y los clips de las Live Photos (`IMG_1234.HEIC` + `IMG_1234.MOV`).
- Valen HEIC, JPEG y PNG. Las fotos que llegan por WhatsApp pierden fecha y lugar, y no entran solas en la selección.
- Para cambiar el nombre de un viaje, añádelo otra vez: elige la misma carpeta y escribe el nuevo. Lo que ya habías hecho
  se conserva.
- También aparecen solas las carpetas que pongas dentro de `samples/`, por ejemplo `samples/Mi viaje/`; git las ignora.

Para el vídeo hace falta una canción: súbela desde la web o cópiala en `music/`.

## Cómo se usa

**Vídeo.** Elige el viaje y pulsa «Analizar fotos». Cuando termine verás las fotos elegidas, las descartadas
(con su motivo) y los duplicados; con los botones de cada foto la fijas o la excluyes. Escoge canción, duración, formato y
plantilla, y pulsa «Generar vídeo».

**Álbum.** Pasa a «Álbum» en la cabecera y pulsa «Crear álbum». Puedes cambiar qué fotos entran, la maqueta de cada pliego, los
encuadres (mover, ampliar, girar, inclinar, voltear), los títulos y pies, el estilo y el número de páginas, y deshacer
cualquier cambio. «Exportar PDF» genera el interior y la cubierta, y avisa de lo que no convenga imprimir.

La primera vez que se analiza un viaje grande (unas 600 fotos) puede tardar varios minutos; después queda guardado y los
cambios son inmediatos. Los resultados se guardan en `output/`.

Si añades fotos a un viaje ya analizado, pulsa «Volver a analizar» en «Vídeo». Para que el álbum también las tenga en
cuenta, ejecuta `uv run resumen album make "samples/Mi viaje"` (o la ruta de su carpeta, si está en otro sitio): conserva
lo que hayas cambiado.

## Privacidad: qué se descarga y qué no sale nunca

La app solo escucha en `127.0.0.1`: nadie de tu red puede entrar. Las fotos, sus coordenadas, los nombres y las
canciones **no se envían a ningún sitio**. Sí se descargan, una sola vez y solo cuando hacen falta, datos públicos:

| Qué | De dónde | Tamaño | Qué revela |
|---|---|---|---|
| Modelo CLIP (reconoce qué hay en las fotos) | Hugging Face | ≈ 600 MB | nada |
| Detector de caras y modelo estético | GitHub | < 1 MB | nada |
| Nombres de barrios y monumentos | GeoNames | 1–15 MB por país; los enormes, hasta 100 | los países del viaje |
| Línea de costa | Natural Earth | ≈ 4 MB | nada |
| Plano de calles tras las rutas | OpenFreeMap | 1–5 MB por ciudad | la zona, por cuadros de unos 2 km o más |

Como en cualquier descarga, esos servicios ven además tu dirección IP. La instalación baja también las dependencias de
Python y de la web (PyPI, PyTorch y npm), y la página para programadores `/api/docs`, si la abres, carga su visor de
internet (jsDelivr).

Si prefieres que no se pida el plano de calles, pon esto en `config.local.yaml`:

```yaml
album: {maps: {city: {enabled: false}}}
```

El primer análisis necesita conexión, por los modelos. Después todo funciona sin ella; si falta algo por descargar, el
álbum sale con mapas más sencillos y solo con nombres de ciudades.

## Ajustes

[`config.yaml`](config.yaml) reúne todo lo ajustable, comentado: umbrales, pesos, plantillas de vídeo, estilos del álbum.
Para cambiar algo solo en tu equipo, copia [`config.local.example.yaml`](config.local.example.yaml) como
`config.local.yaml` y deja lo que quieras cambiar. Se lee al arrancar: después de cambiarlo, reinicia la app.

## Desde la terminal

El vídeo y el álbum se pueden hacer también con órdenes; solo los retoques del álbum (encuadres, textos, maquetas) son
cosa de la web. Las principales:

```bash
uv run resumen make "samples/Mi viaje" -m "mi canción" -d 60
```

```bash
uv run resumen album make "samples/Mi viaje"
```

La primera hace el vídeo de principio a fin (`-m` es parte del nombre de una canción de `music/`); la segunda, el álbum
hasta el PDF. `uv run resumen --help` y `uv run resumen album --help` enseñan el resto, etapa por etapa.

## Si algo falla

| Síntoma | Solución |
|---|---|
| «Falta ffmpeg» o «ffmpeg no trae drawtext» | `uv run resumen doctor` dice qué falta. En macOS hace falta `ffmpeg-full`, no `ffmpeg`. Si está en otro sitio, pon la ruta en `config.local.yaml`. |
| En Windows, un error al cargar `torch` (`c10.dll`, `msvcp140.dll`) | Faltan las bibliotecas de Visual C++: `winget install Microsoft.VCRedist.2015+.x64`. |
| El puerto 8000 está ocupado | `uv run resumen serve --port 8010` |
| Al pulsar «Elegir carpeta…» no veo ninguna ventana | Puede haber quedado detrás del navegador: búscala o pulsa «Volver a abrirla». En Linux hace falta `zenity` o `kdialog`. |
| «El sistema no deja leer…» en un Mac | Da permiso a la terminal en Ajustes del Sistema → Privacidad y seguridad → Archivos y carpetas. |
| Un viaje ha desaparecido de la lista | Su carpeta ya no está donde estaba. Si es un disco externo, conéctalo; si la has movido, vuelve a añadirla y a analizarla. |
| No aparece mi carpeta de `samples/`, o sale con «0 fotos» | Tiene que ser una carpeta, no un enlace ni un alias, con fotos HEIC, JPEG o PNG. |
| El equipo se queda sin memoria | Baja los `workers` en `config.local.yaml` (el ejemplo trae los valores). |
| Casi todas mis fotos salen descartadas por «sin fecha» | Expórtalas como originales: las que vienen de apps de mensajería pierden la fecha. |
| Quiero empezar de cero con un viaje | Borra su carpeta de `.cache/`: se llama como el viaje cuando lo añadiste (sin signos como «:» y, si ya había otra igual, con un número detrás) o, si está en `samples/`, como su carpeta. `.cache/trips.json` dice cuál es la de cada uno. Se pierden también las ediciones de ese álbum; las fotos no se tocan. |

## Desarrollo

```bash
uv run resumen serve --dev
```

Arranca la API y la web con recarga al guardar (web en <http://127.0.0.1:5173>). En macOS y Linux, `./dev.sh` hace lo mismo.

```bash
uv run pytest
```

```bash
uv run ruff check && uv run ruff format --check
```

```bash
npm --prefix frontend run check
```

- [`docs/arquitectura.md`](docs/arquitectura.md): las piezas, quién depende de quién y dónde tocar cada cosa.
- [`docs/album.md`](docs/album.md): cómo se construye el álbum.
- [`docs/decisiones-video.md`](docs/decisiones-video.md) y [`docs/decisiones-album.md`](docs/decisiones-album.md): qué se
  probó, qué se midió y por qué quedó así.

## Créditos

- Nombres de lugares: [GeoNames](https://www.geonames.org) (CC BY 4.0).
- Planos: © colaboradores de [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL), esquema de
  [OpenMapTiles](https://openmaptiles.org), servidos por [OpenFreeMap](https://openfreemap.org). El álbum lo menciona en
  el colofón cuando los usa, como pide la licencia. Costa: [Natural Earth](https://www.naturalearthdata.com) (dominio público).
- Tipografías: Cormorant Garamond, Montserrat y Pacifico (SIL Open Font License; textos en [`assets/fonts/`](assets/fonts)).
- Modelos: [CLIP](https://github.com/openai/CLIP) vía [OpenCLIP](https://github.com/mlfoundations/open_clip),
  [YuNet](https://github.com/opencv/opencv_zoo) y [LAION Aesthetic Predictor](https://github.com/LAION-AI/aesthetic-predictor).

La música es cosa tuya: usa canciones sobre las que tengas derechos si vas a publicar el vídeo.
