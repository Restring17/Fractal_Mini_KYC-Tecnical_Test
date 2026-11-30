"""What the onboarding use cases need from the outside world."""

from typing import Protocol

from app.onboarding.domain.models import ImageAnalysis


class ImageInspector(Protocol):
    """Validates and measures an image in memory."""

    def inspect(self, content: bytes) -> ImageAnalysis:
        """Measure the image.

        CPU-bound and synchronous: async callers must run it in a worker thread.

        Raises:
            UnsupportedImageError: not a JPEG or PNG that can be processed safely.
            BlurryImageError: sharpness below the configured minimum.
        """
        ...
