import threading
from dataclasses import replace
from datetime import UTC, date, datetime
from functools import partial

import pytest

from app.onboarding.domain.checks import default_checks
from app.onboarding.domain.errors import (
    AttemptNotFoundError,
    BlurryImageError,
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    PersistenceError,
    UnreadableDocumentNumberError,
    UnsupportedImageError,
)
from app.onboarding.domain.evaluation import (
    AttemptStatus,
    ReasonCode,
    StatusThresholds,
    evaluate_attempt,
)
from app.onboarding.domain.history import AttemptPage
from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis
from app.onboarding.domain.rules import FlagType
from app.onboarding.service import GetAttemptDetail, ListAttempts, VerifyIdentity, lima_date
from tests.onboarding.builders import DETAIL, DOCUMENT, IMAGE, SUMMARY
from tests.onboarding.fakes import (
    CREATED_AT,
    PUBLIC_ID,
    FakeExtractor,
    FakeInspector,
    FakeReader,
    FakeRepository,
)

TODAY = date(2031, 5, 10)  # not the real date: the injected one must be used
EMAIL = "ana@example.com"


class Scenario:
    def __init__(
        self,
        document: ExtractedDocument | Exception = DOCUMENT,
        image: ImageAnalysis | Exception = IMAGE,
        thresholds: StatusThresholds | None = None,
        error: Exception | None = None,
    ) -> None:
        self.inspector = FakeInspector(image)
        self.extractor = FakeExtractor(document)
        self.repository = FakeRepository(error)
        self.verify = VerifyIdentity(
            inspector=self.inspector,
            extractor=self.extractor,
            attempts=self.repository,
            evaluate=partial(
                evaluate_attempt,
                checks=default_checks(120),
                thresholds=thresholds or StatusThresholds(),
            ),
            today=lambda: TODAY,
        )


async def test_a_good_reading_is_verified_and_recorded() -> None:
    scenario = Scenario()

    recorded = await scenario.verify(EMAIL, b"image")

    assert scenario.inspector.images == scenario.extractor.images == [b"image"]
    assert scenario.repository.attempts == [recorded.attempt]
    assert (recorded.public_id, recorded.created_at) == (PUBLIC_ID, CREATED_AT)
    attempt = recorded.attempt
    assert attempt.email == EMAIL
    assert attempt.reading.document == DOCUMENT
    assert attempt.reading.image == IMAGE
    assert attempt.evaluation.score == 100
    assert attempt.evaluation.flags == ()
    assert attempt.evaluation.status is AttemptStatus.VERIFIED


async def test_the_image_is_inspected_outside_the_event_loop() -> None:
    scenario = Scenario()

    await scenario.verify(EMAIL, b"image")

    assert scenario.inspector.thread is not threading.main_thread()


async def test_a_different_previous_email_is_flagged() -> None:
    scenario = Scenario()
    await scenario.verify("other@example.com", b"image")

    recorded = await scenario.verify(EMAIL, b"image")

    assert recorded.attempt.evaluation.flags == (FlagType.EMAIL_MISMATCH,)
    assert recorded.attempt.evaluation.status is AttemptStatus.IN_REVIEW


async def test_the_emails_of_another_dni_do_not_count() -> None:
    scenario = Scenario()
    await scenario.verify("other@example.com", b"image")
    scenario.extractor.result = ExtractedDocument(full_name="LUIS ROJAS", dni="12345678")

    recorded = await scenario.verify(EMAIL, b"image")

    assert FlagType.EMAIL_MISMATCH not in recorded.attempt.evaluation.flags


@pytest.mark.parametrize(
    ("birth_date", "status"),
    [
        (date(2013, 5, 10), AttemptStatus.VERIFIED),  # turns 18 today
        (date(2013, 5, 11), AttemptStatus.REJECTED),
    ],
)
async def test_the_age_is_measured_on_the_attempt_date(
    birth_date: date, status: AttemptStatus
) -> None:
    scenario = Scenario(document=replace(DOCUMENT, birth_date=birth_date))

    recorded = await scenario.verify(EMAIL, b"image")

    assert recorded.attempt.evaluation.status is status


async def test_a_rejected_attempt_is_also_recorded() -> None:
    scenario = Scenario(document=replace(DOCUMENT, birth_date=date(2020, 1, 1)))

    recorded = await scenario.verify(EMAIL, b"image")

    assert recorded.attempt.evaluation.reason is ReasonCode.UNDER_AGE
    assert scenario.repository.attempts == [recorded.attempt]


async def test_the_configured_thresholds_are_used() -> None:
    # Without a face, the score is 80: below the default 85, but not below 80.
    image = replace(IMAGE, face_detected=False)
    thresholds = StatusThresholds(rejection=60, verification=80)

    default = await Scenario(image=image).verify(EMAIL, b"image")
    lower = await Scenario(image=image, thresholds=thresholds).verify(EMAIL, b"image")

    assert default.attempt.evaluation.status is AttemptStatus.IN_REVIEW
    assert lower.attempt.evaluation.status is AttemptStatus.VERIFIED


@pytest.mark.parametrize("error", [UnsupportedImageError(), BlurryImageError()])
async def test_a_rejected_image_never_reaches_the_ai(error: Exception) -> None:
    scenario = Scenario(image=error)

    with pytest.raises(type(error)):
        await scenario.verify(EMAIL, b"image")

    assert scenario.extractor.images == []
    assert scenario.repository.attempts == []


@pytest.mark.parametrize(
    "error",
    [
        DocumentNotRecognizedError(),
        UnreadableDocumentNumberError(),
        ExtractionUnavailableError(),
    ],
)
async def test_nothing_is_recorded_without_a_reading(error: Exception) -> None:
    scenario = Scenario(document=error)

    with pytest.raises(type(error)):
        await scenario.verify(EMAIL, b"image")

    assert scenario.repository.attempts == []


async def test_a_recording_failure_is_not_hidden() -> None:
    with pytest.raises(PersistenceError):
        await Scenario(error=PersistenceError()).verify(EMAIL, b"image")


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 11, 30, 4, 59, tzinfo=UTC), date(2026, 11, 29)),
        (datetime(2026, 11, 30, 5, 0, tzinfo=UTC), date(2026, 11, 30)),
    ],
)
def test_the_day_changes_at_midnight_in_lima(now: datetime, expected: date) -> None:
    assert lima_date(now) == expected


# --- UC-02: attempt history -------------------------------------------------------------------


@pytest.mark.parametrize(("page", "offset"), [(1, 0), (2, 20), (10_000, 199_980)])
async def test_each_page_has_20_attempts(page: int, offset: int) -> None:
    reader = FakeReader()

    result = await ListAttempts(reader)(status=None, search=None, page=page)

    assert reader.queries == [(None, None, 20, offset)]
    assert result == AttemptPage((SUMMARY,), total=1)


async def test_the_filters_reach_the_query() -> None:
    reader = FakeReader()

    await ListAttempts(reader)(status=AttemptStatus.REJECTED, search="41326541", page=1)

    assert reader.queries == [(AttemptStatus.REJECTED, "41326541", 20, 0)]


async def test_an_attempt_is_found_by_its_public_id() -> None:
    assert await GetAttemptDetail(FakeReader())(DETAIL.public_id) == DETAIL


async def test_an_unknown_attempt_is_an_error() -> None:
    with pytest.raises(AttemptNotFoundError):
        await GetAttemptDetail(FakeReader())("00000000-0000-0000-0000-000000000000")


async def test_a_failed_query_is_not_hidden() -> None:
    reader = FakeReader(PersistenceError())

    with pytest.raises(PersistenceError):
        await ListAttempts(reader)(status=None, search=None, page=1)
    with pytest.raises(PersistenceError):
        await GetAttemptDetail(reader)(DETAIL.public_id)
