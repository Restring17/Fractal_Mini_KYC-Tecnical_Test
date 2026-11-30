"""T-21: UC-02 end to end, with the real application and database."""

import httpx
import pytest
from alembic.config import Config
from pymysql.connections import Connection

from app.main import create_app
from app.shared.config import Settings
from tests.faq_chat.fakes import FakeAssistant
from tests.integration.test_operator_procedures import UNKNOWN_ID
from tests.integration.test_procedures import register
from tests.onboarding.fakes import FakeExtractor

pytestmark = pytest.mark.integration

URL = "/api/v1/verifications"


async def test_the_operator_finds_and_opens_an_attempt(db: Connection, migrated: Config) -> None:
    first, _ = register(db, status="REJECTED", reason_code="UNDER_AGE")
    second, _ = register(db, flags=["DOCUMENT_EXPIRED"])
    register(db, dni="10714515", email="luis@example.com")
    app = create_app(Settings(), extractor=FakeExtractor(), assistant=FakeAssistant().adapters())

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        everything = (await client.get(URL)).json()
        by_dni = (await client.get(URL, params={"q": "41326541"})).json()
        by_both = (
            await client.get(URL, params={"q": "Ana@example.com", "status": "REJECTED"})
        ).json()
        last_page = (await client.get(URL, params={"page": 10_000})).json()
        detail = (await client.get(f"{URL}/{second}")).json()
        unknown = await client.get(f"{URL}/{UNKNOWN_ID}")

    assert everything["total"] == 3
    assert ([item["id"] for item in by_dni["items"]], by_dni["total"]) == ([second, first], 2)
    assert ([item["id"] for item in by_both["items"]], by_both["total"]) == ([first], 1)
    assert (last_page["items"], last_page["total"]) == ([], 3)
    assert (detail["id"], detail["flags"]) == (second, ["DOCUMENT_EXPIRED"])
    assert [other["id"] for other in detail["otherAttempts"]] == [first]
    assert (unknown.status_code, unknown.json()["code"]) == (404, "not_found")
