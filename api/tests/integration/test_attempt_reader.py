"""T-21: the attempt reader against the real stored procedures."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pymysql.connections import Connection

from app.onboarding.adapters.mysql_repository import MySqlAttemptRepository
from app.onboarding.domain.evaluation import AttemptStatus, Evaluation, ReasonCode
from app.onboarding.domain.history import AttemptDetail, AttemptPage, AttemptSummary
from app.onboarding.domain.models import ExtractedDocument
from tests.integration.test_mysql_repository import database, repository
from tests.integration.test_operator_procedures import UNKNOWN_ID
from tests.integration.test_procedures import rows
from tests.onboarding.builders import DETAIL, DOCUMENT, EVALUATION, SUMMARY, attempt

__all__ = ["database", "repository"]  # fixtures

pytestmark = pytest.mark.integration


async def _register(
    repository: MySqlAttemptRepository,
    document: ExtractedDocument = DOCUMENT,
    evaluation: Evaluation = EVALUATION,
) -> tuple[AttemptSummary, AttemptDetail]:
    """Record an attempt and return how it should be read."""
    recorded = await repository.register(attempt(document=document, evaluation=evaluation))
    public_id, created_at = recorded.public_id, recorded.created_at
    return (
        replace(SUMMARY, public_id=public_id, created_at=created_at),
        replace(DETAIL, public_id=public_id, created_at=created_at, other_attempts=()),
    )


async def _list(
    repository: MySqlAttemptRepository,
    status: AttemptStatus | None = None,
    search: str | None = None,
    offset: int = 0,
) -> AttemptPage:
    return await repository.list_attempts(status=status, search=search, limit=2, offset=offset)


async def test_attempts_are_listed_with_utc_dates_and_the_total(
    repository: MySqlAttemptRepository,
) -> None:
    summaries = [(await _register(repository))[0] for _ in range(3)]

    page = await _list(repository)

    assert page == AttemptPage((summaries[2], summaries[1]), total=3)
    assert page.items[0].created_at.utcoffset() == timedelta(0)
    assert isinstance(page.items[0].status, AttemptStatus)
    assert abs(datetime.now(UTC) - page.items[0].created_at) < timedelta(minutes=1)
    assert await _list(repository, offset=2) == AttemptPage((summaries[0],), total=3)


async def test_each_filter_is_applied(repository: MySqlAttemptRepository) -> None:
    summary, _ = await _register(repository)
    found = AttemptPage((summary,), total=1)
    nothing = AttemptPage((), total=0)

    assert await _list(repository, status=AttemptStatus.IN_REVIEW) == found
    assert await _list(repository, status=AttemptStatus.VERIFIED) == nothing
    assert await _list(repository, search=DOCUMENT.dni) == found
    assert await _list(repository, search="ana@example.com") == found
    assert await _list(repository, search="12345678") == nothing
    assert await _list(repository, AttemptStatus.VERIFIED, DOCUMENT.dni) == nothing


async def test_an_attempt_is_read_in_full(repository: MySqlAttemptRepository) -> None:
    other, _ = await _register(repository)
    _, expected = await _register(repository)

    found = await repository.find(expected.public_id)

    assert found == replace(expected, other_attempts=(other,))
    assert found is not None
    assert found.created_at.utcoffset() == timedelta(0)
    assert [check.passed for check in found.checks] == [True, True, False, True]
    assert all(isinstance(check.passed, bool) for check in found.checks)


async def test_unread_fields_and_no_flags_are_read_back(
    repository: MySqlAttemptRepository,
) -> None:
    document = ExtractedDocument(full_name="", dni=DOCUMENT.dni)
    evaluation = Evaluation(EVALUATION.checks, 80, (), AttemptStatus.REJECTED, ReasonCode.UNDER_AGE)
    _, expected = await _register(repository, document, evaluation)

    assert await repository.find(expected.public_id) == replace(
        expected,
        document=document,
        flags=(),
        status=AttemptStatus.REJECTED,
        reason=ReasonCode.UNDER_AGE,
    )


async def test_the_recorded_points_are_returned_as_they_are(
    repository: MySqlAttemptRepository, db: Connection
) -> None:
    _, expected = await _register(repository)
    rows(db, "UPDATE attempt_check SET points = 25 WHERE check_type = 'NAME'")

    found = await repository.find(expected.public_id)

    assert found is not None
    assert [(c.points, c.max_points) for c in found.checks] == [
        (35, 35),
        (25, 30),
        (0, 20),
        (15, 15),
    ]


async def test_the_only_connection_still_works_after_each_read(
    repository: MySqlAttemptRepository,
) -> None:
    """Result sets left unread would break the next query of the connection."""
    _, expected = await _register(repository)

    for _ in range(2):
        assert (await _list(repository)).total == 1
        assert await repository.find(expected.public_id) == expected
        assert await repository.find(UNKNOWN_ID) is None
        assert await repository.previous_emails(DOCUMENT.dni) == {"ana@example.com"}
