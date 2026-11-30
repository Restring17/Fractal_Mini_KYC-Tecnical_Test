"""Image decoding shared by the adapters, so they all accept the same files."""

import cv2
import numpy as np
from cv2.typing import MatLike

from app.onboarding.domain.errors import UnsupportedImageError


def decode_image(content: bytes) -> MatLike:
    """Decode to 8-bit BGR, applying the EXIF orientation."""
    image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise UnsupportedImageError("The image could not be decoded")
    return image
