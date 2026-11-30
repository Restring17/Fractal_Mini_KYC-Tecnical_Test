"""Images built in memory for the adapter tests."""

import struct
import zlib
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageFilter

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
SPECIMEN = Path(__file__).parent / "samples" / "reniec-specimen-dnie2.jpg"


def encode(image: Image.Image, image_format: str) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def plain(width: int, height: int, image_format: str = "PNG") -> bytes:
    return encode(Image.new("L", (width, height), 128), image_format)


def png_chunk(kind: bytes, data: bytes) -> bytes:
    checksum = zlib.crc32(kind + data)
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)


def png_header(width: int, height: int) -> bytes:
    """An IHDR chunk for 8-bit RGB, without pixel data."""
    return png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))


def noise(width: int, height: int) -> Image.Image:
    """A sharp texture: every pixel is independent of its neighbours."""
    return Image.effect_noise((width, height), 80)


def specimen_on_texture(*, blurred: bool) -> bytes:
    """The specimen on a sharp, textured background, covering more than the central 70 %."""
    with Image.open(SPECIMEN) as image:
        document = image.convert("RGB")
    if blurred:
        document = document.filter(ImageFilter.GaussianBlur(6))
    width, height = document.size
    photo = noise(round(width * 1.3), round(height * 1.3)).convert("RGB")
    photo.paste(document, ((photo.width - width) // 2, (photo.height - height) // 2))
    return encode(photo, "PNG")
