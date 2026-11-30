"""`AttemptRepository` on the stored procedures (RF-REG-05). It holds no rules."""

import asyncio
import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import cast

import pymysql

from app.onboarding.domain.attempt import Attempt, RecordedAttempt
from app.onboarding.domain.errors import PersistenceError
from app.shared.database import Cursor, Database

_REGISTER = (
    "CALL sp_register_attempt(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
    "@public_id, @created_at)"
)
# Session variables come back as text, so the timestamp needs a cast.
_REGISTER_OUTPUT = "SELECT @public_id, CAST(@created_at AS DATETIME(3))"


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
