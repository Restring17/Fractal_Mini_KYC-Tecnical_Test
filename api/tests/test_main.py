from typing import cast

import pytest
from pydantic import SecretStr

from app.main import create_app
from app.shared.config import Settings, get_settings
from app.shared.database import Database
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase


class BrokenExtractor(FakeExtractor):
    async def close(self) -> None:
        raise RuntimeError("close failed")


async def test_lifespan_opens_and_closes_the_resources() -> None:
    database, extractor = FakeDatabase(), FakeExtractor()
    app = create_app(Settings(), cast(Database, database), extractor)

    async with app.router.lifespan_context(app):
        assert database.connected
        assert not database.closed
        assert not extractor.closed

    assert extractor.closed
    assert database.closed


async def test_the_database_is_closed_even_if_the_extractor_fails_to_close() -> None:
    database = FakeDatabase()
    app = create_app(Settings(), cast(Database, database), BrokenExtractor())

    with pytest.raises(RuntimeError, match="close failed"):
        async with app.router.lifespan_context(app):
            pass

    assert database.closed


def test_create_app_builds_its_dependencies_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    get_settings.cache_clear()
    try:
        app = create_app()
    finally:
        get_settings.cache_clear()

    assert isinstance(app.state.database, Database)


def test_the_api_does_not_start_without_a_gemini_key() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        create_app(Settings(gemini_api_key=SecretStr("")))
