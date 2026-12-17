# Arquitectura

Una API local en Python (FastAPI) y una web en React. Todo el trabajo pesado está en el paquete `resumen`, que también
se puede usar desde la terminal: la web y la CLI llaman a las mismas funciones.

## El recorrido de los datos

Cada etapa lee el JSON de la anterior y escribe el suyo en `.cache/<carpeta>/`, así que se puede probar por separado y
repetir solo lo que cambia.

```
samples/<carpeta>/
   │
   ├─ ingest   → assets.json       qué fotos hay: fecha, lugar, pares de Live Photo, miniaturas
   ├─ analyze  → analysis.json     nitidez, exposición, caras, movimiento, CLIP (caro, en caché)
   │             embeddings.npz
   │
   ├─ VÍDEO
   │   ├─ select    → selection.json   las N mejores, en orden
   │   ├─ timeline  → timeline.json    planos sobre los beats de la canción   ← contrato central
   │   └─ render    → output/<carpeta>_<plantilla>_<formato>.mp4
   │
   └─ ÁLBUM
       ├─ album story   → story.json   capítulos, escenas, fotos elegidas y reservas
       ├─ album layout  → album.json   pliegos con fotos, textos y mapas en mm   ← contrato central
       └─ album render  → output/<carpeta>_album_30x30.pdf y _cubierta.pdf
```

Los dos contratos tienen su JSON Schema en esta carpeta: [`timeline.schema.json`](timeline.schema.json) y
[`album.schema.json`](album.schema.json). Los motores de salida (FFmpeg, ReportLab, la web) solo leen el contrato: se
pueden cambiar sin tocar lo demás.

Lo que decide el usuario se guarda aparte y se aplica al rehacer: `overrides.json` para el vídeo (fotos fijadas o
excluidas) y `album_overrides.json` para el álbum (fotos, papeles, pliegos, encuadres, textos, estilo).

## El código

```
src/resumen/
  core/      rutas, configuración, errores, caché, progreso, programas externos, descargas
  photos/    lo común a vídeo y álbum
    ingest/    leer la carpeta: emparejar Live Photos, EXIF, miniaturas en sRGB
    analyze/   medir cada foto: calidad, caras, movimiento, CLIP
    select/    filtros con motivo, duplicados, puntuación, reparto y variedad
  video/
    music/     canciones: de dónde vienen, validación, beats y energía
    timeline/  de la canción y las fotos a la lista de planos
    render/    FFmpeg: un segmento por plano, montaje, textos y audio
  album/
    story/       el viaje: capítulos, escenas, nombres y fotos elegidas
    places/      nomenclátor de barrios y monumentos (GeoNames)
    geometry/    medidas del libro, retícula y encuadres con giro
    templates/   las maquetas: de página, de pliego y especiales
    crop/        qué parte de la foto se ve en cada hueco
    pagination/  qué fotos van en cada pliego y con qué maqueta
    layout/      junta todo lo anterior en el libro
    texts/       tipografía, títulos, pies y colofón
    maps/        mapas de ruta, costa y plano de la ciudad
    edits/       lo que cambia el usuario
    pdf/         PDF de imprenta y sus comprobaciones
    view/        vista HTML para revisar la maqueta
  api/       rutas HTTP, trabajos en segundo plano y su progreso (SSE)
  cli/       las órdenes `resumen …`
  system/    `resumen doctor` y `resumen serve`

frontend/src/
  app/       arranque, cabecera y elección de carpeta
  video/     página del vídeo
  album/     página del álbum
  shared/    cliente HTTP, componentes y utilidades comunes
```

### Quién puede usar a quién

```
core  ←  photos  ←  video
                 ←  album      ←  api, cli
```

- Las dependencias van en un solo sentido. **`video` y `album` no se importan entre sí:** lo que necesiten los dos va a
  `photos` o a `core` (lo vigila `tests/core/test_dependencies.py`). En la web pasa lo mismo: `app` → `video` | `album`
  → `shared`.
- `system` solo usa `core` y `photos`, y arranca la API por su nombre, sin importarla.
- Entre paquetes se importa con la ruta completa (`from resumen.core.jsonio import …`); dentro del mismo, relativa.
- Las rutas se usan como `paths.CACHE`, nunca importadas sueltas: así los tests las cambian en un solo sitio.

## Dónde tocar

| Quiero… | Sitio |
|---|---|
| Cambiar un umbral, un peso o un texto por defecto | `config.yaml` |
| Añadir una plantilla de vídeo | `config.yaml`, sección `templates` |
| Añadir un estilo de álbum | `config.yaml`, sección `album.styles` |
| Añadir una maqueta | `album/templates/definitions.py` (los tests comprueban que encaje en la retícula) |
| Medir algo nuevo de cada foto | un extractor en `photos/analyze/`, con su versión |
| Puntuar las fotos de otra forma | una clase `Scorer` en `photos/select/scoring.py` |
| Otra fuente de música | una clase `MusicSource` en `video/music/sources.py` |
| Otro motor de vídeo o de PDF | leer `timeline.json` o `album.json` |
| Una ruta de la API | `api/routes/`; la lógica, en el paquete que toque |

## Reglas que evitan sorpresas

- **`samples/` y `music/` son de solo lectura.** Los derivados van a `.cache/` y los resultados a `output/`.
- **La caché se invalida sola:** los derivados se nombran por ruta + fecha + tamaño del original, y las medidas, por
  extractor y versión. Si cambias cómo se calcula algo, sube su `*_VERSION`: solo se recalcula eso.
- **Todo es determinista:** las mismas fotos con los mismos ajustes dan el mismo vídeo y el mismo álbum.
- **Los errores que el usuario puede arreglar son `UserError`:** la web los enseña como mensaje y la CLI sin traza.
- **Solo local:** la API escucha en `127.0.0.1` y rechaza peticiones que vengan de otras webs. Nada que salga a internet
  puede llevar fotos, coordenadas, nombres ni títulos; qué se descarga está en el [README](../README.md).

## Tests

`tests/` repite la estructura del paquete. Casi todo se prueba con datos inventados, así que corre en un clon recién
hecho. Los que necesitan un viaje real analizado llevan la marca `local` y se saltan si no lo hay.
