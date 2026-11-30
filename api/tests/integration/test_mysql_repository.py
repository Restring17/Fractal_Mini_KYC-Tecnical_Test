"""T-18: the attempt repository against the real stored procedures."""

import time
from collections.abc import AsyncGenerator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from alembic.config import Config
from pymysql.connections import Connection

from app.onboarding.adapters.mysql_repository import MySqlAttemptRepository
from app.onboarding.domain.errors import PersistenceError
from app.onboarding.domain.evaluation import AttemptStatus, Evaluation, ReasonCode
from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis
from app.shared.config import Settings
from app.shared.database import Database
from tests.integration.test_procedures import rows
from tests.onboarding.builders import DOCUMENT, EVALUATION, attempt

pytestmark = pytest.mark.integration


@pytest.fixture
async def database(db: Connection, migrated: Config) -> AsyncGenerator[Database]:
    # A single connection, so each test also proves that it can be reused.
    database = Database(Settings(db_pool_max_size=1))
    await database.connect()
    try:
        yield database
    finally:
        await database.close()


@pytest.fixture
def repository(database: Database) -> MySqlAttemptRepository:
    return MySqlAttemptRepository(database)


async def test_an_attempt_is_recorded_with_all_its_data(
    repository: MySqlAttemptRepository, db: Connection
) -> None:
    recorded = await repository.register(attempt())

    assert recorded.attempt == attempt()
    assert str(UUID(recorded.public_id)) == recorded.public_id
    assert recorded.created_at.utcoffset() == timedelta(0)
    assert abs(datetime.now(UTC) - recorded.created_at) < timedelta(minutes=1)
    assert rows(
        db,
        "SELECT email, extracted_full_name, extracted_dni, extracted_check_digit, "
        "extracted_birth_date, extracted_expiry_date, sharpness, score, status, reason_code, "
        "flag_count, created_at FROM verification_attempt WHERE public_id = %s",
        recorded.public_id,
    ) == [
        (
            "ana@example.com",
            "ANA QUISPE",
            "41326541",
            "5",
            date(1990, 1, 31),
            date(2099, 1, 31),
            Decimal("781.25"),
            80,
            "IN_REVIEW",
            "FLAGGED",
            2,
            recorded.created_at.replace(tzinfo=None),
        )
    ]
    assert rows(db, "SELECT check_type, passed, points FROM attempt_check ORDER BY 1") == [
        ("CHECK_DIGIT", 1, 35),
        ("NAME", 1, 30),
        ("FACE", 0, 0),
        ("SHARPNESS", 1, 15),
    ]
    assert rows(db, "SELECT flag_type FROM attempt_flag ORDER BY 1") == [
        ("EMAIL_MISMATCH",),
        ("DOCUMENT_EXPIRED",),
    ]


async def test_unread_fields_and_no_flags_are_recorded(
    repository: MySqlAttemptRepository, db: Connection
) -> None:
    evaluation = Evaluation(EVALUATION.checks, 80, (), AttemptStatus.REJECTED, ReasonCode.UNDER_AGE)
    document = ExtractedDocument(full_name="", dni="41326541")

    await repository.register(attempt(document=document, evaluation=evaluation))

    assert rows(
        db,
        "SELECT extracted_full_name, extracted_check_digit, extracted_birth_date, "
        "extracted_expiry_date, flag_count FROM verification_attempt",
    ) == [("", None, None, None, 0)]


@pytest.mark.filterwarnings("error")
async def test_a_sharpness_with_many_decimals_is_rounded_without_a_warning(
    repository: MySqlAttemptRepository, db: Connection
) -> None:
    """MySQL rounds it too, but with a "Data truncated" warning on every attempt."""
    image = ImageAnalysis(sharpness=781.2567891234567, face_detected=True)

    await repository.register(attempt(image=image))

    assert rows(db, "SELECT sharpness FROM verification_attempt") == [(Decimal("781.26"),)]


async def test_names_keep_their_accents(repository: MySqlAttemptRepository, db: Connection) -> None:
    document = ExtractedDocument(full_name="JOSÉ ÑAHUI O'HIGGINS", dni="41326541")

    await repository.register(attempt(document=document))

    assert rows(db, "SELECT full_name FROM customer") == [("JOSÉ ÑAHUI O'HIGGINS",)]


async def test_a_new_customer_has_no_previous_emails(repository: MySqlAttemptRepository) -> None:
    assert await repository.previous_emails("41326541") == frozenset()


async def test_previous_emails_are_the_ones_of_that_dni(
    repository: MySqlAttemptRepository,
) -> None:
    other = ExtractedDocument(full_name="LUIS ROJAS", dni="12345678")
    await repository.register(attempt())
    await repository.register(attempt(email="a.quispe@example.com"))
    await repository.register(attempt(email="luis@example.com", document=other))

    assert await repository.previous_emails(DOCUMENT.dni) == {
        "ana@example.com",
        "a.quispe@example.com",
    }


async def test_a_database_error_records_nothing_and_the_connection_still_works(
    repository: MySqlAttemptRepository, db: Connection
) -> None:
    broken = Evaluation(EVALUATION.checks, 101, (), AttemptStatus.VERIFIED, ReasonCode.FLAGGED)

    with pytest.raises(PersistenceError):
        await repository.register(attempt(evaluation=broken))

    assert rows(db, "SELECT COUNT(*) FROM customer") == [(0,)]
    await repository.register(attempt())
    assert rows(db, "SELECT COUNT(*) FROM verification_attempt") == [(1,)]


async def test_a_blocked_database_times_out_and_the_connection_is_replaced(
    database: Database, repository: MySqlAttemptRepository, db: Connection
) -> None:
    """A connection cancelled halfway must never serve another request."""
    await repository.register(attempt())
    impatient = MySqlAttemptRepository(database, timeout_seconds=0.5)
    db.begin()
    rows(db, "SELECT id FROM customer WHERE dni = %s FOR UPDATE", DOCUMENT.dni)

    started_at = time.perf_counter()
    with pytest.raises(PersistenceError) as caught:
        await impatient.register(attempt(email="late@example.com"))

    assert isinstance(caught.value.__cause__, TimeoutError)
    assert time.perf_counter() - started_at < 5
    db.rollback()
    assert await repository.previous_emails("12345678") == frozenset()
    assert "ana@example.com" in await repository.previous_emails(DOCUMENT.dni)
