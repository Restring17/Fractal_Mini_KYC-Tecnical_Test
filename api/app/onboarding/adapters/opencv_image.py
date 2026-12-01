"""`ImageInspector` with Pillow (format and size) and OpenCV (decoding and measurements)."""

import math
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import cast

import cv2
import numpy as np
from cv2.typing import MatLike
from PIL import Image

from app.onboarding.adapters.decoding import decode_image
from app.onboarding.domain.errors import BlurryImageError, UnsupportedImageError
from app.onboarding.domain.models import ImageAnalysis

# Covers the default resolution of current phones (12 to 24 MP); about 75 MB once decoded.
_MAX_PIXELS = 25_000_000
# Resizing to a fixed width multiplies the height: a 1 x N image would exhaust the memory.
_MAX_ASPECT_RATIO = 4
# The face is searched, and the centre measured, at this width.
_ANALYSIS_WIDTH = 1000
# Without a text area, left out on each side of the image (the central 70 % remains).
_BORDER = 0.15
# YuNet (MIT, see models/LICENSE), the export recommended for OpenCV 5.
_FACE_MODEL = Path(__file__).parent / "models" / "face_detection_yunet_2026may.onnx"
# Below OpenCV's 0.9 default, which misses the colour photo of a blue DNI sample (0.89).
_FACE_MIN_SCORE = 0.8
# Counterclockwise quarter turns. A phone held flat over the document may not record its
# orientation, so EXIF cannot fix it, and YuNet misses sideways and upside-down faces.
_QUARTER_TURNS = (0, 3, 2, 1)
# The text area, from the top left corner of the face and in widths and heights of the face. On
# the front of every DNI format, the text is to the right of the photo.
_TEXT_LEFT, _TEXT_RIGHT = 1.4, 4.6
_TEXT_TOP, _TEXT_BOTTOM = -0.3, 1.5
_MIN_VISIBLE_TEXT = 0.8
# A fixed face width makes the sharpness comparable across distances and resolutions.
_FACE_WIDTH = 100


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
        """Measure the sharpness of the text, which a sharp background cannot raise.

        Without a face and its text area, it measures the centre, which a background can raise.
        That is safe because the missing points of the face keep the attempt from being Verified.
        """
        _check_size(*_read_size(content))
        image = decode_image(content)
        small = _resize(image)
        text_sharpness = self._measure_text(image, small)
        sharpness = (
            _measure_sharpness(_crop_centre(small)) if text_sharpness is None else text_sharpness
        )
        if sharpness < self._min_sharpness:
            raise BlurryImageError("The image is too blurry")
        return ImageAnalysis(sharpness=sharpness, face_detected=text_sharpness is not None)

    def _measure_text(self, image: MatLike, small: MatLike) -> float | None:
        """Return the lowest sharpness of the text areas found in the four orientations.

        YuNet can also find a blurry face upside down. The area to its right is then on the other
        side, where a sharp background would hide the blur. `small` is the image at the analysis
        width.
        """
        measures: list[float] = []
        for turns in _QUARTER_TURNS:
            # `rot90` returns a view, so the full image is not copied. OpenCV needs a copy.
            turned = np.ascontiguousarray(np.rot90(small, turns))
            face = self._find_largest_face(turned)
            text = None if face is None else _crop_text(np.rot90(image, turns), turned, face)
            if text is not None:
                measures.append(_measure_sharpness(text))
        return min(measures, default=None)

    def _find_largest_face(self, image: MatLike) -> MatLike | None:
        """A DNI repeats its photo in a smaller size, with no text to its right."""
        height, width = image.shape[:2]
        # The detector keeps the input size and its buffers as state: one image at a time.
        with self._face_detector_lock:
            self._face_detector.setInputSize((width, height))
            _, faces = self._face_detector.detect(image)
        # The stubs leave out that OpenCV returns None when there are no faces.
        found = cast("MatLike | None", faces)
        if found is None:
            return None
        # Each row starts with x, y, width and height.
        return found[np.argmax(found[:, 2] * found[:, 3])]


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


def _resize(image: MatLike) -> MatLike:
    height, width = image.shape[:2]
    # INTER_AREA averages when shrinking, so it adds no false detail; it is not meant to enlarge.
    interpolation = cv2.INTER_AREA if width > _ANALYSIS_WIDTH else cv2.INTER_LINEAR
    size = (_ANALYSIS_WIDTH, round(height * _ANALYSIS_WIDTH / width))
    return cv2.resize(image, size, interpolation=interpolation)


def _crop_text(image: MatLike, small: MatLike, face: MatLike) -> MatLike | None:
    """Crop the text area from the full image, or return None if too little of it is visible.

    `face` is in pixels of `small`, the same image at the analysis width.
    """
    height, width = small.shape[:2]
    x, y, face_width, face_height = (float(value) for value in face[:4])
    left, right = x + _TEXT_LEFT * face_width, x + _TEXT_RIGHT * face_width
    top, bottom = y + _TEXT_TOP * face_height, y + _TEXT_BOTTOM * face_height
    total = (right - left) * (bottom - top)
    left, right = max(left, 0), min(right, width)
    top, bottom = max(top, 0), min(bottom, height)
    visible = max(right - left, 0) * max(bottom - top, 0)
    if visible < _MIN_VISIBLE_TEXT * total:
        return None
    scale: float = image.shape[1] / width
    # Rounded outwards, so the crop is never empty.
    rows = slice(math.floor(top * scale), math.ceil(bottom * scale))
    columns = slice(math.floor(left * scale), math.ceil(right * scale))
    text = np.ascontiguousarray(image[rows, columns])
    factor = _FACE_WIDTH / (face_width * scale)
    interpolation = cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR
    return cv2.resize(text, None, fx=factor, fy=factor, interpolation=interpolation)


def _crop_centre(image: MatLike) -> MatLike:
    height, width = image.shape[:2]
    top, left = round(height * _BORDER), round(width * _BORDER)
    return image[top : height - top, left : width - left]


def _measure_sharpness(image: MatLike) -> float:
    """Return the variance of the Laplacian, which is low when there are few sharp edges."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())
