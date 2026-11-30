"""`ImageInspector` with Pillow (format and size) and OpenCV (decoding and measurements)."""

from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import cast

import cv2
import numpy as np
from cv2.typing import MatLike
from PIL import Image

from app.onboarding.domain.errors import BlurryImageError, UnsupportedImageError
from app.onboarding.domain.models import ImageAnalysis

# Covers the default resolution of current phones (12 to 24 MP); about 75 MB once decoded.
_MAX_PIXELS = 25_000_000
# Resizing to a fixed width multiplies the height: a 1 x N image would exhaust the memory.
_MAX_ASPECT_RATIO = 4
# A fixed width makes the sharpness comparable across resolutions.
_ANALYSIS_WIDTH = 1000
# Left out on each side: a sharp background must not hide a blurry document (70 % remains).
_BORDER = 0.15
# YuNet (MIT, see models/LICENSE), the export recommended for OpenCV 5.
_FACE_MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2026may.onnx"
# Below OpenCV's 0.9 default, which misses the colour photo of a blue DNI sample (0.89).
_FACE_MIN_SCORE = 0.8


class OpenCvImageInspector:
    """Checks ordered by cost. The image only lives in memory (RF-REG-06)."""

    def __init__(self, min_sharpness: float) -> None:
        self._min_sharpness = min_sharpness
        # Loaded once: a missing or corrupt model fails at startup, not on a submission.
        self._face_detector = cv2.FaceDetectorYN.create(
            str(_FACE_MODEL), "", (_ANALYSIS_WIDTH, _ANALYSIS_WIDTH), _FACE_MIN_SCORE
        )
        self._face_detector_lock = Lock()

    def inspect(self, content: bytes) -> ImageAnalysis:
        _check_size(*_read_size(content))
        image = _resize(_decode(content))
        sharpness = _measure_sharpness(image)
        if sharpness < self._min_sharpness:
            raise BlurryImageError("The image is too blurry")
        return ImageAnalysis(sharpness=sharpness, face_detected=self._has_face(image))

    def _has_face(self, image: MatLike) -> bool:
        height, width = image.shape[:2]
        # The detector keeps the input size and its buffers as state: one image at a time.
        with self._face_detector_lock:
            self._face_detector.setInputSize((width, height))
            _, faces = self._face_detector.detect(image)
        # The stubs leave out that OpenCV returns None when there are no faces.
        return cast("MatLike | None", faces) is not None


def _read_size(content: bytes) -> tuple[int, int]:
    """Identify the format by its signature (RNF-12) and read the size without decoding."""
    try:
        # Restricting the parsers also keeps the rest of Pillow's formats out of reach.
        with Image.open(BytesIO(content), formats=("JPEG", "PNG")) as image:
            return image.size
    except Image.DecompressionBombError as error:
        raise UnsupportedImageError("The image has too many pixels") from error
    except (OSError, ValueError) as error:
        # OSError: unknown signature or truncated header. ValueError: oversized metadata.
        raise UnsupportedImageError("The file is not a JPEG or PNG image") from error


def _check_size(width: int, height: int) -> None:
    if width * height > _MAX_PIXELS:
        raise UnsupportedImageError("The image has too many pixels")
    if max(width, height) > _MAX_ASPECT_RATIO * min(width, height):
        raise UnsupportedImageError("The image is too elongated")


def _decode(content: bytes) -> MatLike:
    """Decode to 8-bit BGR, applying the EXIF orientation."""
    image = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise UnsupportedImageError("The image could not be decoded")
    return image


def _resize(image: MatLike) -> MatLike:
    height, width = image.shape[:2]
    # INTER_AREA averages when shrinking, so it adds no false detail; it is not meant to enlarge.
    interpolation = cv2.INTER_AREA if width > _ANALYSIS_WIDTH else cv2.INTER_LINEAR
    size = (_ANALYSIS_WIDTH, round(height * _ANALYSIS_WIDTH / width))
    return cv2.resize(image, size, interpolation=interpolation)


def _measure_sharpness(image: MatLike) -> float:
    """Return the variance of the Laplacian on the central region."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    top, left = round(height * _BORDER), round(width * _BORDER)
    center = gray[top : height - top, left : width - left]
    return float(cv2.Laplacian(center, cv2.CV_64F).var())
