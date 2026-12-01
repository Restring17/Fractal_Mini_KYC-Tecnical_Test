"""Failures that are hard to cause in a real MySQL. The rest is in `tests/integration/`."""

import pymysql
import pytest

from app.onboarding.adapters.mysql_repository import MySqlAttemptRepository
from app.onboarding.domain.errors import PersistenceError
from app.shared.config import Settings
from app.shared.database import Database
from tests.onboarding.builders import attempt
from tests.shared.fakes import FakePool, RecordingPoolFactory


@pytest.mark.parametrize(
    "error", [pymysql.err.OperationalError(2013, "lost"), ConnectionResetError()]
)
async def test_a_lost_connection_is_a_persistence_error(error: Exception) -> None:
    database = Database(Settings(), pool_factory=RecordingPoolFactory(FakePool(error=error)))
    await database.connect()
    repository = MySqlAttemptRepository(database)

    with pytest.raises(PersistenceError) as caught:
        await repository.register(attempt())

    assert caught.value.__cause__ is error
    with pytest.raises(PersistenceError):
        await repository.previous_emails("41326541")
    with pytest.raises(PersistenceError):
        await repository.list_attempts(status=None, search=None, limit=20, offset=0)
    with pytest.raises(PersistenceError):
        await repository.find("0f8fad5b-d9cb-469f-a165-70867728950e")
