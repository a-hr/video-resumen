"""Etapa 4: render con FFmpeg → output/<carpeta>_<plantilla>_<formato>.mp4

Solo lee timeline.json. Pasos:
1. Segmentos (uno por plano) en paralelo, cacheados por hash en .cache/<carpeta>/segments/.
2. Montaje del vídeo: cortes secos (concat) o fundidos centrados en el corte (xfade),
   textos con drawtext y fundidos de entrada/salida → H.264 yuv420p BT.709.
3. Audio: el tramo de la canción con sus fundidos → AAC, y mux final con +faststart.
"""

from .ffmpeg import probe_output
from .pipeline import run_render

__all__ = ["probe_output", "run_render"]
