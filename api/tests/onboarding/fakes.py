"""In-memory versions of the onboarding ports."""

import threading
from datetime import UTC, datetime

from app.onboarding.domain.attempt import Attempt, RecordedAttempt
from app.onboarding.domain.evaluation import AttemptStatus
from app.onboarding.domain.history import AttemptDetail, AttemptPage
from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis
from tests.onboarding.builders import DETAIL, DOCUMENT, IMAGE, SUMMARY

PUBLIC_ID = "0f8fad5b-d9cb-469f-a165-70867728950e"
CREATED_AT = datetime(2026, 11, 29, 15, 30, 0, 250_000, tzinfo=UTC)


class FakeInspector:
    def __init__(self, result: ImageAnalysis | Exception = IMAGE) -> None:
        self.result = result
        self.images: list[bytes] = []
        self.thread: threading.Thread | None = None

    def inspect(self, content: bytes) -> ImageAnalysis:
        self.images.append(content)
        self.thread = threading.current_thread()
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class FakeExtractor:
    def __init__(self, result: ExtractedDocument | Exception = DOCUMENT) -> None:
        self.result = result
        self.images: list[bytes] = []
        self.closed = False

    async def extract(self, content: bytes) -> ExtractedDocument:
        self.images.append(content)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result

    async def close(self) -> None:
        self.closed = True


class FakeRepository:
    """Remembers the attempts, like the database does."""

    def __init__(self, error: Exception | None = None) -> None:
        self.attempts: list[Attempt] = []
        self.error = error

    async def previous_emails(self, dni: str) -> frozenset[str]:
        return frozenset(a.email for a in self.attempts if a.reading.document.dni == dni)

    async def register(self, attempt: Attempt) -> RecordedAttempt:
        if self.error is not None:
            raise self.error
        self.attempts.append(attempt)
        return RecordedAttempt(attempt, PUBLIC_ID, CREATED_AT)


class FakeReader:
    """Knows one attempt and remembers how the list was queried."""

    def __init__(self, error: Exception | None = None) -> None:
        self.queries: list[tuple[AttemptStatus | None, str | None, int, int]] = []
        self.error = error

    async def list_attempts(
        self, *, status: AttemptStatus | None, search: str | None, limit: int, offset: int
    ) -> AttemptPage:
        if self.error is not None:
            raise self.error
        self.queries.append((status, search, limit, offset))
        return AttemptPage((SUMMARY,), total=1)

    async def find(self, public_id: str) -> AttemptDetail | None:
        if self.error is not None:
            raise self.error
        return DETAIL if public_id == DETAIL.public_id else None
