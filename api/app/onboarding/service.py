"""Onboarding use cases. They coordinate the ports; the rules are in the domain."""

import asyncio
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta, timezone

from app.onboarding.domain.attempt import Attempt, RecordedAttempt
from app.onboarding.domain.errors import AttemptNotFoundError
from app.onboarding.domain.evaluation import AttemptStatus, Evaluation
from app.onboarding.domain.history import AttemptDetail, AttemptPage
from app.onboarding.domain.models import AttemptContext, Reading
from app.onboarding.ports import (
    AttemptReader,
    AttemptRepository,
    DocumentExtractor,
    ImageInspector,
)

PAGE_SIZE = 20  # RF-OPE-03

# Fixed: Peru has no daylight saving time, and the slim image has no time zone database.
_LIMA = timezone(timedelta(hours=-5))


def lima_date(now: datetime) -> date:
    """Return the calendar day in Lima, where the customers are.

    With the UTC day, after 19:00 in Lima an 18th birthday or an expiry date would be a day off.
    """
    return now.astimezone(_LIMA).date()


def _today() -> date:
    return lima_date(datetime.now(UTC))


class VerifyIdentity:
    """UC-01: inspect the image, read the document, evaluate it and record the attempt.

    The steps go from cheapest to most expensive. Any error before the last one records nothing
    (RF-ONB-11). A rejection by the domain rules is a result, not an error, and is recorded.
    """

    def __init__(
        self,
        *,
        inspector: ImageInspector,
        extractor: DocumentExtractor,
        attempts: AttemptRepository,
        evaluate: Callable[[Reading, AttemptContext], Evaluation],
        today: Callable[[], date] = _today,
    ) -> None:
        self._inspector = inspector
        self._extractor = extractor
        self._attempts = attempts
        self._evaluate = evaluate
        self._today = today

    async def __call__(self, email: str, image: bytes) -> RecordedAttempt:
        """Verify one submission. `email` arrives already normalised.

        Raises the errors of the three ports.
        """
        analysis = await asyncio.to_thread(self._inspector.inspect, image)
        document = await self._extractor.extract(image)
        reading = Reading(document, analysis)
        context = AttemptContext(
            email=email,
            previous_emails=await self._attempts.previous_emails(document.dni),
            attempt_date=self._today(),
        )
        attempt = Attempt(email, reading, self._evaluate(reading, context))
        return await self._attempts.register(attempt)


class ListAttempts:
    """UC-02: one page of the history, newest first."""

    def __init__(self, attempts: AttemptReader) -> None:
        self._attempts = attempts

    async def __call__(
        self, *, status: AttemptStatus | None, search: str | None, page: int
    ) -> AttemptPage:
        """Return a page, counted from 1. After the last one, it has no attempts."""
        return await self._attempts.list_attempts(
            status=status, search=search, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE
        )


class GetAttemptDetail:
    """UC-02: one attempt and the customer's other ones."""

    def __init__(self, attempts: AttemptReader) -> None:
        self._attempts = attempts

    async def __call__(self, public_id: str) -> AttemptDetail:
        """Return the attempt.

        Raises:
            AttemptNotFoundError: no attempt has that ID.
            PersistenceError: the query failed.
        """
        detail = await self._attempts.find(public_id)
        if detail is None:
            raise AttemptNotFoundError
        return detail
