"""`AttemptRepository` and `AttemptReader` on the stored procedures. It holds no rules."""

import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from typing import cast

import pymysql

from app.onboarding.domain.attempt import Attempt, RecordedAttempt
from app.onboarding.domain.checks import CheckType
from app.onboarding.domain.errors import PersistenceError
from app.onboarding.domain.evaluation import AttemptStatus, ReasonCode
from app.onboarding.domain.history import (
    AttemptDetail,
    AttemptPage,
    AttemptSummary,
    RecordedCheck,
)
from app.onboarding.domain.models import ExtractedDocument
from app.onboarding.domain.rules import FlagType
from app.shared.database import Cursor, Database

_REGISTER = (
    "CALL sp_register_attempt(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
    "@public_id, @created_at)"
)
# Session variables come back as text, so the timestamp needs a cast.
_REGISTER_OUTPUT = "SELECT @public_id, CAST(@created_at AS DATETIME(3))"

# Rows, in the column order of the procedures.
type _SummaryRow = tuple[str, datetime, str, str, str, int, str, int]
type _AttemptRow = tuple[
    str, datetime, str, str, str, str | None, date | None, date | None, int, str, str
]
type _CheckRow = tuple[str, int, int]


class MySqlAttemptRepository:
    def __init__(self, database: Database, timeout_seconds: float = 5) -> None:
        self._database = database
        self._timeout_seconds = timeout_seconds

    async def previous_emails(self, dni: str) -> frozenset[str]:
        async with self._cursor() as cursor:
            await cursor.execute("CALL sp_get_customer_emails(%s)", (dni,))
            rows = cast("list[tuple[str]]", await cursor.fetchall())
        return frozenset(email for (email,) in rows)

    async def register(self, attempt: Attempt) -> RecordedAttempt:
        async with self._cursor() as cursor:
            await cursor.execute(_REGISTER, _parameters(attempt))
            # Same connection: the output variables belong to its session.
            await cursor.execute(_REGISTER_OUTPUT)
            [(public_id, created_at)] = cast("list[tuple[str, datetime]]", await cursor.fetchall())
        return RecordedAttempt(attempt, public_id, created_at.replace(tzinfo=UTC))

    async def list_attempts(
        self, *, status: AttemptStatus | None, search: str | None, limit: int, offset: int
    ) -> AttemptPage:
        async with self._cursor() as cursor:
            await cursor.execute(
                "CALL sp_list_attempts(%s, %s, %s, %s)",
                (status.value if status else None, search, limit, offset),
            )
            found = cast("list[_SummaryRow]", await cursor.fetchall())
            await cursor.nextset()
            [(total,)] = cast("list[tuple[int]]", await cursor.fetchall())
        return AttemptPage(tuple(_summary(row) for row in found), total)

    async def find(self, public_id: str) -> AttemptDetail | None:
        async with self._cursor() as cursor:
            await cursor.execute("CALL sp_get_attempt_detail(%s)", (public_id,))
            attempts = cast("list[_AttemptRow]", await cursor.fetchall())
            await cursor.nextset()
            checks = cast("list[_CheckRow]", await cursor.fetchall())
            await cursor.nextset()
            flags = cast("list[tuple[str]]", await cursor.fetchall())
            await cursor.nextset()
            others = cast("list[_SummaryRow]", await cursor.fetchall())
        return _detail(attempts[0], checks, flags, others) if attempts else None

    @asynccontextmanager
    async def _cursor(self) -> AsyncGenerator[Cursor]:
        """Lend a cursor and limit the whole operation.

        aiomysql closes a connection that is cancelled halfway, so it never goes back to the
        pool. After a timeout, the attempt may still have been recorded.
        """
        try:
            async with (
                asyncio.timeout(self._timeout_seconds),
                self._database.connection() as connection,
                connection.cursor() as cursor,
            ):
                yield cursor
        except (pymysql.err.Error, OSError) as error:  # TimeoutError is an OSError
            raise PersistenceError("The database operation failed") from error


def _parameters(attempt: Attempt) -> tuple[object, ...]:
    document, image = attempt.reading.document, attempt.reading.image
    evaluation = attempt.evaluation
    checks = [
        {"type": check.check_type, "passed": int(check.passed), "points": check.points}
        for check in evaluation.checks
    ]
    return (
        document.dni,
        document.full_name,
        document.birth_date,
        attempt.email,
        document.check_digit,
        document.expiry_date,
        round(image.sharpness, 2),  # DECIMAL(10, 2): more decimals raise a warning
        evaluation.score,
        evaluation.status.value,
        evaluation.reason.value,
        json.dumps(checks),
        json.dumps(evaluation.flags),
    )


def _summary(row: _SummaryRow) -> AttemptSummary:
    public_id, created_at, email, full_name, dni, score, status, flag_count = row
    return AttemptSummary(
        public_id=public_id,
        created_at=created_at.replace(tzinfo=UTC),
        email=email,
        full_name=full_name,
        dni=dni,
        score=score,
        status=AttemptStatus(status),
        flag_count=flag_count,
    )


def _detail(
    attempt: _AttemptRow,
    checks: list[_CheckRow],
    flags: list[tuple[str]],
    others: list[_SummaryRow],
) -> AttemptDetail:
    public_id, created_at, email, full_name, dni, check_digit = attempt[:6]
    birth_date, expiry_date, score, status, reason = attempt[6:]
    return AttemptDetail(
        public_id=public_id,
        created_at=created_at.replace(tzinfo=UTC),
        email=email,
        document=ExtractedDocument(full_name, dni, check_digit, birth_date, expiry_date),
        score=score,
        status=AttemptStatus(status),
        reason=ReasonCode(reason),
        checks=tuple(
            RecordedCheck(CheckType(check_type), bool(passed), points)
            for check_type, passed, points in checks
        ),
        flags=tuple(FlagType(flag) for (flag,) in flags),
        other_attempts=tuple(_summary(row) for row in others),
    )
