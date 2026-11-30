import pymysql
import pytest

from app.shared.config import Settings
from app.shared.database import Database
from tests.shared.fakes import FakePool, RecordingPoolFactory


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {"mysql_password": "pw", "db_connect_timeout_seconds": 0.2}
    values.update(overrides)
    return Settings.model_validate(values)


async def test_connect_creates_an_empty_pool_with_the_settings() -> None:
    factory = RecordingPoolFactory(FakePool())
    database = Database(_settings(mysql_host="db", mysql_port=3307), pool_factory=factory)

    await database.connect()

    assert factory.kwargs["host"] == "db"
    assert factory.kwargs["port"] == 3307
    assert factory.kwargs["password"] == "pw"
    assert factory.kwargs["minsize"] == 0
    assert factory.kwargs["charset"] == "utf8mb4"


async def test_ping_is_false_before_connecting() -> None:
    assert await Database(_settings()).ping() is False


async def test_a_connection_cannot_be_borrowed_before_connecting() -> None:
    with pytest.raises(RuntimeError, match="not open"):
        Database(_settings()).connection()


async def test_ping_is_true_when_the_connection_answers() -> None:
    database = Database(_settings(), pool_factory=RecordingPoolFactory(FakePool()))
    await database.connect()

    assert await database.ping() is True


@pytest.mark.parametrize(
    "error", [pymysql.err.OperationalError(2003, "refused"), ConnectionRefusedError()]
)
async def test_ping_is_false_when_the_database_fails(error: BaseException) -> None:
    database = Database(_settings(), pool_factory=RecordingPoolFactory(FakePool(error=error)))
    await database.connect()

    assert await database.ping() is False


async def test_ping_is_false_when_the_database_hangs() -> None:
    pool = FakePool(delay=1)
    database = Database(
        _settings(db_connect_timeout_seconds=0.05), pool_factory=RecordingPoolFactory(pool)
    )
    await database.connect()

    assert await database.ping() is False


async def test_close_releases_the_pool_once() -> None:
    pool = FakePool()
    database = Database(_settings(), pool_factory=RecordingPoolFactory(pool))
    await database.connect()

    await database.close()
    await database.close()

    assert pool.closed
    assert pool.waited
    assert await database.ping() is False


async def test_real_pool_reports_an_unreachable_database() -> None:
    database = Database(_settings(mysql_host="127.0.0.1", mysql_port=1))
    await database.connect()
    try:
        assert await database.ping() is False
    finally:
        await database.close()
