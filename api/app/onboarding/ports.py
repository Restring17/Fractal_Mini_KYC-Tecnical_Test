"""What the onboarding use cases need from the outside world."""

from typing import Protocol

from app.onboarding.domain.attempt import Attempt, RecordedAttempt
from app.onboarding.domain.evaluation import AttemptStatus
from app.onboarding.domain.history import AttemptDetail, AttemptPage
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

    async def close(self) -> None:
        """Release the connections when the application stops."""
        ...


class AttemptRepository(Protocol):
    """What UC-01 needs to record an attempt. Every method raises `PersistenceError` if it fails."""

    async def previous_emails(self, dni: str) -> frozenset[str]:
        """Return the emails of the previous attempts of a DNI (RF-VER-08)."""
        ...

    async def register(self, attempt: Attempt) -> RecordedAttempt:
        """Record the customer, attempt, checks and flags, all or nothing (RF-REG-04)."""
        ...


class AttemptReader(Protocol):
    """What the operator reads (UC-02). Every method raises `PersistenceError` if it fails."""

    async def list_attempts(
        self, *, status: AttemptStatus | None, search: str | None, limit: int, offset: int
    ) -> AttemptPage:
        """Return the matching attempts, newest first (RF-OPE-01, RF-OPE-03 to RF-OPE-05).

        `search` is an exact DNI or a normalised email. `None` means no filter.
        """
        ...

    async def find(self, public_id: str) -> AttemptDetail | None:
        """Return one attempt and the customer's other ones (RF-OPE-06, RF-OPE-07)."""
        ...
