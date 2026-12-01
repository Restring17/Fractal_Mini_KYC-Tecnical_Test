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

ALLOWED = "http://localhost:8080"


@pytest.fixture
async def client() -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(
        Settings(allowed_origins=(ALLOWED,)),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client


async def test_allowed_origin_gets_the_cors_header(client: httpx.AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": ALLOWED})

    assert response.headers["access-control-allow-origin"] == ALLOWED


async def test_other_origin_gets_no_cors_header(client: httpx.AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "https://evil.example"})

    assert "access-control-allow-origin" not in response.headers


async def test_preflight_from_an_allowed_origin_is_accepted(client: httpx.AsyncClient) -> None:
    response = await client.options(
        "/health",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED


async def test_preflight_from_another_origin_is_rejected(client: httpx.AsyncClient) -> None:
    response = await client.options(
        "/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )

    assert response.status_code == 400
