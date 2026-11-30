"""T-18: UC-01 end to end. Only Gemini's network answer is replaced, by a recorded one."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from alembic.config import Config
from pymysql.connections import Connection

from app.main import create_app
from app.shared.config import Settings
from tests.faq_chat.fakes import FakeAssistant
from tests.integration.test_procedures import rows
from tests.onboarding.adapters.gemini import FakeGemini, recorded
from tests.onboarding.adapters.images import SPECIMEN, specimen_on_texture

pytestmark = pytest.mark.integration


@asynccontextmanager
async def _client(
    gemini: FakeGemini, settings: Settings | None = None
) -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(
        settings or Settings(),
        extractor=gemini.extractor(),
        assistant=FakeAssistant().adapters(),
    )
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client


async def _submit(
    client: httpx.AsyncClient, email: str = "ana@example.com", image: bytes | None = None
) -> httpx.Response:
    content = SPECIMEN.read_bytes() if image is None else image
    return await client.post(
        "/api/v1/verifications",
        data={"email": email},
        files={"document": ("dni.jpg", content, "image/jpeg")},
    )


async def test_a_submission_is_read_evaluated_and_recorded(
    db: Connection, migrated: Config
) -> None:
    async with _client(FakeGemini(recorded("specimen"))) as client:
        first = await _submit(client, email=" Ana@Example.com ")
        repeated = await _submit(client)
        other_email = await _submit(client, email="other@example.com")

    assert [r.status_code for r in (first, repeated, other_email)] == [201] * 3
    body: dict[str, Any] = first.json()
    assert {check["type"]: check["passed"] for check in body["checks"]} == dict.fromkeys(
        ("CHECK_DIGIT", "NAME", "FACE", "SHARPNESS"), True
    )
    assert body["score"] == 100
    assert "EMAIL_MISMATCH" not in repeated.json()["flags"]
    assert "EMAIL_MISMATCH" in other_email.json()["flags"]
    assert rows(db, "SELECT COUNT(*) FROM customer") == [(1,)]
    assert rows(
        db,
        "SELECT email, extracted_dni, score, status FROM verification_attempt WHERE public_id = %s",
        body["id"],
    ) == [("ana@example.com", body["document"]["dni"], 100, body["status"])]


async def test_a_blurry_image_never_reaches_gemini_and_records_nothing(
    db: Connection, migrated: Config
) -> None:
    gemini = FakeGemini(recorded("specimen"))

    async with _client(gemini) as client:
        response = await _submit(client, image=specimen_on_texture(blurred=True))

    assert (response.status_code, response.json()["code"]) == (422, "blurry_image")
    assert gemini.requests == []
    assert rows(db, "SELECT COUNT(*) FROM verification_attempt") == [(0,)]


@pytest.mark.parametrize(
    ("recording", "status", "code"),
    [
        ("not-a-document", 422, "document_not_recognized"),
        ("unreadable", 422, "unreadable_document_number"),
        ("truncated", 503, "ai_unavailable"),
    ],
)
async def test_a_failed_reading_records_nothing(
    db: Connection, migrated: Config, recording: str, status: int, code: str
) -> None:
    async with _client(FakeGemini(recorded(recording))) as client:
        response = await _submit(client)

    assert (response.status_code, response.json()["code"]) == (status, code)
    assert rows(db, "SELECT COUNT(*) FROM customer") == [(0,)]


async def test_an_unreachable_database_is_a_controlled_error() -> None:
    settings = Settings(mysql_host="127.0.0.1", mysql_port=1)

    async with _client(FakeGemini(recorded("specimen")), settings) as client:
        response = await _submit(client)

    assert (response.status_code, response.json()["code"]) == (500, "internal_error")
    assert "127.0.0.1" not in response.text


async def test_each_threshold_comes_from_the_settings(db: Connection, migrated: Config) -> None:
    # Each case needs its own value in its own place: swapping two of them fails the test.
    blurry = Settings(sharpness_min=1e6, sharpness_optimal=1e6)
    not_optimal = Settings(sharpness_optimal=1e6)
    rejected = Settings(sharpness_optimal=1e6, score_reject=86, score_verify=90)

    results: list[tuple[int, object, object]] = []
    for settings in (blurry, not_optimal, rejected):
        async with _client(FakeGemini(recorded("specimen")), settings) as client:
            response = await _submit(client)
        body = response.json()
        results.append((response.status_code, body.get("score"), body.get("reason")))

    assert results[0] == (422, None, None)
    assert results[1][:2] == (201, 85)
    assert results[1][2] != "LOW_SCORE"
    assert results[2] == (201, 85, "LOW_SCORE")
