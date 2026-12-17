"""Generador local de vídeo-resumen."""

import os

# Antes de importar cv2/huggingface en cualquier proceso (los workers heredan el entorno)
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")  # en Windows casi nunca los hay, y no pasa nada
