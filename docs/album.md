# Cómo se construye el álbum

De 500–1000 fotos de unas vacaciones a un libro de 30×30 cm listo para imprimir: las mejores fotos, en orden, separadas
por ciudades y barrios según cuántas haya, con portada, aperturas de capítulo, mapas y cierre. Todo es automático y todo
se puede cambiar.

Por qué cada cosa quedó así: [decisiones-album.md](decisiones-album.md). Los valores citados están en la sección `album` de
[`config.yaml`](../config.yaml).

## 1. La historia (`album/story` → `story.json`)

1. **Candidatas.** Pasan los mismos filtros, puntuación y agrupado de duplicados que el vídeo.
2. **Fuera del viaje.** Los bloques pequeños y alejados en el tiempo se apartan, salvo que se fijen.
3. **Capítulos.** Un capítulo es un tramo seguido en el mismo destino. Los tramos con pocas fotos se integran en el vecino
   como excursión, si están cerca, o como escena «En ruta».
4. **Escenas.** Dentro del capítulo se corta por huecos de tiempo y por distancia. Cada escena toma el nombre del
   monumento o barrio que mejor la describe, del nomenclátor de GeoNames (se descarga una vez por país y se consulta sin conexión).
5. **Páginas.** Su número crece con la raíz del número de candidatas y se reparte entre capítulos según su volumen.
6. **Fotos.** Cada escena recibe un cupo y lo llena buscando calidad y variedad (paisaje, gente, detalle). Quedan además
   fotos de reserva, para que la maqueta tenga margen.
7. **Papeles.** Portada, apertura de cada capítulo y cierre.

## 2. La maqueta (`album/layout` → `album.json`)

Todo se mide en milímetros de pliego, sobre una retícula de 12×12 con una sola separación entre fotos. Esa regularidad es
lo que le da aspecto de libro y no de collage.

- **Paginación.** Para cada capítulo se buscan a la vez qué fotos van en cada pliego, con qué maqueta y en qué hueco. Una
  programación dinámica elige la combinación de menor coste: cuenta lo que se recorta, la resolución, que las escenas no
  se partan, el ritmo entre pliegos densos y despejados y el color de las páginas enfrentadas.
- **Recorte.** Cada hueco enseña la ventana que conserva las caras y lo más llamativo. Cortar una cara o llevarla al
  pliegue cuesta tanto que solo pasa si no hay otra salida.
- **Textos y mapas.** Título, aperturas, rótulos de escena, pies de foto y colofón, medidos con la tipografía real. Los
  mapas dibujan la ruta sobre el plano de la ciudad o, en viajes largos, sobre la costa.
- **Estilos.** Clásico (serif, fotos a sangre) y Minimal (palo seco, márgenes amplios). Son cambios sobre la
  configuración base: no alteran qué fotos entran.

## 3. Las ediciones (`album/edits` → `album_overrides.json`)

Lo que cambia el usuario se guarda como **restricciones** y el libro se rehace siempre desde ellas. Deshacer es volver al
documento anterior.

Mientras solo se retocan textos, encuadres o estilo, el libro sigue siendo automático. La primera vez que se cambia una
foto, se congela tal como se ve, y desde ahí cada cambio afecta solo a su pliego.

Las claves van por foto (`chapter:<foto>`, `scene:<foto>`, `caption:<foto>`), no por número de capítulo o escena, porque
los números cambian al editar.

## 4. El PDF (`album/pdf` → `output/`)

- Una página por cada página del libro: 300×300 mm más 3 mm de sangrado por lado, con sus cajas de corte, en sRGB.
- Las fotos se sacan del original a 300 ppp y nunca se amplían. Las fuentes van incrustadas.
- La cubierta es un PDF aparte: solo el frente o, con `--wrap`, contra, lomo y frente. El ancho del lomo depende de la
  imprenta: con el suyo, `--spine`.
- Al terminar se vuelve a leer el PDF y se comprueba. Un **error** quiere decir «no lo mandes así»; un **aviso**, «míralo»
  (poca resolución, pocas páginas, una cara cortada).

## Desde la terminal

```bash
uv run resumen album make "samples/Mi viaje"
```

Hace todo, de las fotos al PDF. Por etapas:

```bash
uv run resumen album story "samples/Mi viaje"
```

```bash
uv run resumen album layout "samples/Mi viaje" --style minimal
```

```bash
uv run resumen album render "samples/Mi viaje" --wrap --spine 12
```

Las dos primeras dejan además una página para revisar el resultado: `story.html` y `album.html`, en `.cache/<carpeta>/`.
