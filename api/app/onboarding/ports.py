"""What the onboarding use cases need from the outside world."""

from typing import Protocol

from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis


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


class DocumentExtractor(Protocol):
    """Reads the fields of a DNI. It only receives the image: never the email."""

    async def extract(self, content: bytes) -> ExtractedDocument:
        """Read the document in an image already accepted by `ImageInspector`.

        Raises:
            DocumentNotRecognizedError: not the front of a Peruvian DNI.
            UnreadableDocumentNumberError: the DNI number could not be read.
            ExtractionUnavailableError: the service failed, timed out or gave an invalid answer.
        """
        ...
