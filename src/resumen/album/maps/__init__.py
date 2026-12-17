"""Mapas vectoriales de la ruta: proyección, trazado y etiquetas sin solapes.

Un mapa del álbum es un dibujo mínimo (puntos, ruta discontinua y nombres) que cabe en una
caja de la maqueta, sobre el papel, la costa (`coast`) o el plano de la ciudad (`cityplan`).
Esos dos fondos se descargan una vez (los servidores ven la zona que se pide, nada más); sin
red, el mapa sale sin fondo. La geometría va en mm relativos a la caja, tal cual la pide
`MapElement` en album.json, y las etiquetas se miden con las fuentes reales
(`texts.Typesetter`) para que no se pisen en ningún motor de salida.

- **Proyección** equirectangular con cos(latitud media): a escala de un viaje (de una
  ciudad a un país) es indistinguible de una conforme y no deforma la caja.
- **Ruta**: un tramo por par de paradas consecutivas distintas, ligeramente combado (más
  elegante que una poligonal y, en las idas y vueltas, los dos tramos no se superponen) y
  cortado antes de llegar a cada punto para que los puntos respiren.
- **Ruta «auto»** (mapas de capítulo): dentro de una ciudad las escenas de varios días van
  y vienen (se vuelve al hotel cada noche) y unirlas en orden dibuja una maraña que no
  cuenta nada. Si la ruta se cruza consigo misma se dibujan solo los puntos y sus nombres.
- **Etiquetas**: colocación voraz por importancia (destinos destacados, luego las escenas
  con más fotos) probando 8 posiciones alrededor del punto. Ni se pisan entre sí ni tocan
  los puntos ni se salen de la caja; pisar la ruta se penaliza por mm de línea tapada. Si
  alguna no cabe se reduce el dibujo y se reintenta, y como último recurso se omite la
  menos importante.
"""
