from collections.abc import AsyncGenerator
from typing import cast

import httpx
import pytest

from app.main import create_app
from app.shared.config import Settings
from app.shared.database import Database
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase


@pytest.fixture
def database() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
async def client(database: FakeDatabase) -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(
        Settings(),
        cast(Database, database),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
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


async def test_health_is_documented_in_openapi(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    assert "503" in schema["paths"]["/health"]["get"]["responses"]
