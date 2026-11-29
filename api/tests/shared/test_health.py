from collections.abc import AsyncGenerator
from typing import cast

import httpx
import pytest

from app.main import create_app
from app.shared.config import Settings
from app.shared.database import Database
from tests.shared.fakes import FakeDatabase


@pytest.fixture
def database() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
async def client(database: FakeDatabase) -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(Settings(), cast(Database, database))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def test_health_is_ok_when_the_database_answers(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}


async def test_health_is_503_when_the_database_is_down(
    client: httpx.AsyncClient, database: FakeDatabase
) -> None:
    database.healthy = False

    response = await client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "down"}


async def test_lifespan_opens_and_closes_the_database() -> None:
    database = FakeDatabase()
    app = create_app(Settings(), cast(Database, database))

    async with app.router.lifespan_context(app):
        assert database.connected
        assert not database.closed

    assert database.closed


async def test_health_is_documented_in_openapi(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "503" in schema["paths"]["/health"]["get"]["responses"]


def test_create_app_builds_its_own_database_from_settings() -> None:
    app = create_app()

    assert isinstance(app.state.database, Database)
