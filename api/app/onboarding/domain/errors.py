"""Reasons why an attempt cannot be evaluated, recorded or read."""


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


class PersistenceError(Exception):
    """The database failed or did not answer in time (RF-REG-08)."""


class AttemptNotFoundError(Exception):
    """No recorded attempt has that public ID."""
