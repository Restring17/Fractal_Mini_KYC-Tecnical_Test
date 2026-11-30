"""Reasons why a submission cannot be evaluated. Nothing is recorded when one is raised."""


class UnsupportedImageError(Exception):
    """The file is not a JPEG or PNG that can be processed safely (RF-ONB-08)."""


class BlurryImageError(Exception):
    """The image sharpness is below the configured minimum (RF-ONB-10)."""


class DocumentNotRecognizedError(Exception):
    """The image is not the front of a Peruvian DNI (RF-EXT-08)."""


class UnreadableDocumentNumberError(Exception):
    """The 8-digit DNI number could not be read (RF-EXT-09)."""


class ExtractionUnavailableError(Exception):
    """The AI service failed, timed out or gave an invalid answer (RF-EXT-10, RF-EXT-11).

    The message says what failed, never what was read from the document.
    """
