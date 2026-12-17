"""Miniatura (~512 px) y versión de trabajo (~2560 px) en sRGB, con la orientación aplicada."""

from __future__ import annotations

import io
from pathlib import Path

import pillow_heif
from PIL import Image, ImageCms, ImageOps

from resumen.core.jsonio import read_json, write_json

pillow_heif.register_heif_opener()
_SRGB = ImageCms.createProfile("sRGB")


class UnreadableImage(ValueError):
    """El fichero está dañado o no es una imagen."""


def to_srgb(im: Image.Image) -> Image.Image:
    """Convierte desde el perfil ICC embebido (Display P3 en iPhone) a sRGB."""
    icc = im.info.get("icc_profile")
    if im.mode not in ("RGB", "RGBA", "L"):
        im = im.convert("RGB")
    if im.mode == "RGBA":
        bg = Image.new("RGB", im.size, (0, 0, 0))
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    if icc and im.mode == "RGB":
        try:
            src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
            return ImageCms.profileToProfile(
                im,
                src,
                _SRGB,
                outputMode="RGB",
                renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            )
        except (ImageCms.PyCMSError, OSError):
            pass
    return im.convert("RGB")


def _read(src: str) -> tuple[Image.Image, tuple[int, int]]:
    """Imagen orientada y en sRGB, con su tamaño real."""
    try:
        with Image.open(src) as im:
            oriented = ImageOps.exif_transpose(im)  # no-op en HEIC (pillow-heif ya aplica irot/imir)
            return to_srgb(oriented), oriented.size
    except MemoryError:
        raise
    except Exception as e:  # cada formato se queja a su manera de un fichero dañado
        raise UnreadableImage(str(e)) from e


def derive(src: str, thumb: str, work: str, thumb_size: int, work_size: int, quality: int) -> dict:
    """Genera los derivados si no existen. Devuelve el tamaño real (ya orientado)."""
    meta_path = Path(work).with_suffix(".json")  # se escribe al final: si está, los otros dos están enteros
    if Path(thumb).exists() and Path(work).exists() and meta_path.exists():
        return read_json(meta_path)
    im, size = _read(src)
    im.thumbnail((work_size, work_size), Image.Resampling.LANCZOS)
    im.save(work, "JPEG", quality=quality, optimize=True)
    im.thumbnail((thumb_size, thumb_size), Image.Resampling.LANCZOS)
    im.save(thumb, "JPEG", quality=85, optimize=True)
    meta = {"width": size[0], "height": size[1]}
    write_json(meta_path, meta)
    return meta
