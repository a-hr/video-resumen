# video-resumen

Web app local que, a partir de una carpeta de fotos y Live Photos, hace dos cosas: un **vídeo-resumen** al ritmo de una
canción y un **álbum impreso** de 30×30 cm en PDF. Comparten ingesta, análisis y caché. Todo en local.

Antes de cambiar algo, lee lo que toque:
- `README.md`: instalación y uso.
- `docs/arquitectura.md`: etapas, paquetes, quién depende de quién y dónde tocar cada cosa.
- `docs/album.md`: cómo se construye el álbum.
- `docs/decisiones-video.md` y `docs/decisiones-album.md`: qué se probó, qué se midió y por qué quedó así. **Consúltalas antes
  de tocar un umbral, un filtro de FFmpeg o la maqueta**, y apunta ahí las decisiones nuevas que no se vean en el código.

## Reglas
- **NUNCA modificar, mover ni borrar nada de `samples/` ni de `music/`.** Solo lectura; los derivados van a `.cache/` y los
  resultados a `output/`. Las cuatro carpetas están fuera de git.
- **Ninguna foto sale del equipo:** nada de servicios externos ni artefactos con fotos, tampoco para enseñar un
  resultado. Las peticiones a internet no llevan fotos, coordenadas, nombres ni títulos.
- **Seguridad local:** la API solo escucha en 127.0.0.1; los nombres de carpeta y fichero que llegan se validan y no
  salen de las carpetas de los viajes, output/ ni .cache/. Una carpeta de fuera de samples/ solo entra si el usuario la
  elige en la ventana del sistema: la API no acepta rutas. Sus fotos, también de solo lectura.
- Interfaz, mensajes y documentación en español.
- Los trabajos grandes van por fases: un commit por fase y parar al final de cada una.
- Todo umbral o peso ajustable va en `config.yaml`, no en el código.
- Tiene que funcionar en macOS, Linux y Windows: rutas con `pathlib`, `encoding="utf-8"`, programas con `core.tools`,
  procesos con `core.parallel`.
- Dependencias en un solo sentido: `core` ← `photos` ← `video` | `album` ← `api`, `cli`. `video` y `album` no se importan
  entre sí. En la web, `app` → `video` | `album` → `shared`.
- Errores que el usuario puede arreglar: `core.errors.UserError`, con un mensaje que diga qué hacer.
- Si cambia cómo se calcula algo que se guarda en caché, sube su `*_VERSION`.
- En los tests y la documentación, nada de viajes reales: datos inventados.

## Comandos
```bash
uv run resumen serve --dev     # API (:8000) y web (:5173) con recarga; ./dev.sh hace lo mismo
uv run resumen serve --open    # como lo usa cualquiera: todo en :8000
uv run resumen doctor          # ¿está todo instalado?
uv run pytest                  # tests (los marcados «local» necesitan un viaje ya analizado)
uv run ruff check && uv run ruff format
npm --prefix frontend run check                       # tipos, lint, tests y build de la web

uv run resumen make samples/<viaje> -m <canción> -d 60   # vídeo de principio a fin
uv run resumen prepare samples/<viaje>                   # ingest + analyze + select + contact_sheet.html
uv run resumen timeline samples/<viaje> -m <canción>     # → timeline.json + timeline.html
uv run resumen render samples/<viaje>                    # → output/*.mp4
uv run resumen album make samples/<viaje>                # álbum hasta el PDF (o por etapas: story, layout, render)
uv run resumen schema && uv run resumen album schema     # regenerar docs/*.schema.json si cambian los modelos
```
Las vistas HTML de depuración quedan en `.cache/<viaje>/`; para verlas, sirve `.cache/` en localhost
(`.claude/launch.json` → `cache-static`).

## Cuidado con
- **Clave y nombre de un viaje** (`core/trips.py`): la clave da nombre a la caché, a los resultados y a las URL; el nombre lo
  escribe el usuario. Nunca `folder.name`.
- **Encuadres con giro:** `album/geometry/framing.py` y `frontend/src/album/lib/framing.ts` son la misma cuenta; se cambian
  a la vez (`tests/fixtures/framing_cases.json` comprueba que coinciden).
- **Contratos** (`timeline.json`, `album.json`): si cambia un modelo, regenerar el esquema; si el álbum gana un campo que
  la web necesita, ampliar también la condición que rehace los libros antiguos (`refresh_old`).
- **Probar a mano el álbum** sin tocar el de verdad: copiar la caché de una carpeta y parchear `paths.CACHE`, como
  hacen los tests.
