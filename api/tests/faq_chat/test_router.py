import json
import logging
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.knowledge_base import load_entries
from app.faq_chat.models import GeneratedAnswer
from app.main import create_app
from app.shared.config import Settings
from app.shared.database import Database
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase

ORIGIN = "http://localhost:8080"
URL = "/api/v1/faq/questions"
PRIVATE = "Mi DNI es 41326541 y me llamo Ana"


@pytest.fixture
def assistant() -> FakeAssistant:
    return FakeAssistant()


@pytest.fixture
def app(assistant: FakeAssistant) -> FastAPI:
    return create_app(
        Settings(allowed_origins=(ORIGIN,)),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        assistant.adapters(),
    )


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
        ) as client,
    ):
        yield client


# --- Answers. ---


async def test_returns_the_answer_with_its_sources(
    client: httpx.AsyncClient, assistant: FakeAssistant
) -> None:
    first = load_entries()[0]
    assistant.generator.result = GeneratedAnswer(True, "Sí.", (first.id, "unknown"))

    response = await client.post(URL, json={"question": "  ¿Qué necesito?\n"})

    assert response.status_code == 200
    assert response.json() == {
        "answered": True,
        "answer": "Sí.",
        "sources": [{"id": first.id, "question": first.question}],
    }
    assert response.headers["cache-control"] == "no-store"
    assert assistant.embedder.questions == ["¿Qué necesito?"]
    [(question, entries)] = assistant.generator.calls
    assert (question, len(entries)) == ("¿Qué necesito?", 3)


async def test_below_the_configured_threshold_the_answer_is_fixed(assistant: FakeAssistant) -> None:
    assistant.embedder.question_vector = [3.0, 4.0]  # Cosine 0.6 with every entry.
    app = create_app(
        Settings(faq_min_similarity=0.61),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        assistant.adapters(),
    )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(URL, json={"question": "¿Qué hora es?"})

    assert (response.status_code, response.json()) == (
        200,
        {
            "answered": False,
            "answer": "No tengo esa información. Para resolver tu duda, contacta con el banco.",
            "sources": [],
        },
    )
    assert assistant.generator.calls == []


# --- Invalid requests. They never reach the AI service. ---


@pytest.mark.parametrize("question", ["a", "ñ" * 500, f"  {'a' * 500}\n"])
async def test_accepts_from_1_to_500_characters(client: httpx.AsyncClient, question: str) -> None:
    assert (await client.post(URL, json={"question": question})).status_code == 200


@pytest.mark.parametrize(
    ("body", "field"),
    [
        pytest.param({"question": ""}, "question", id="empty"),
        pytest.param({"question": " \n\t"}, "question", id="blank"),
        pytest.param({"question": PRIVATE + "a" * 500}, "question", id="too-long"),
        pytest.param({"question": 41326541}, "question", id="not-text"),
        pytest.param({"question": None}, "question", id="null"),
        pytest.param({}, "question", id="missing"),
        pytest.param({"question": PRIVATE, "image": PRIVATE}, "image", id="unknown-field"),
        pytest.param([PRIVATE], "body", id="not-an-object"),
    ],
)
async def test_an_invalid_question_is_rejected_without_quoting_it(
    client: httpx.AsyncClient, assistant: FakeAssistant, body: Any, field: str
) -> None:
    response = await client.post(URL, json=body)

    problem = response.json()
    assert (response.status_code, problem["code"]) == (422, "validation_error")
    assert [error["field"] for error in problem["errors"]] == [field]
    assert "41326541" not in response.text
    assert assistant.embedder.questions == []


@pytest.mark.parametrize("content", [b'{"question": ', b'{"question": "\\ud800"}'])
async def test_text_that_cannot_be_read_is_rejected(
    client: httpx.AsyncClient, assistant: FakeAssistant, content: bytes
) -> None:
    response = await client.post(URL, content=content, headers={"Content-Type": "application/json"})

    assert (response.status_code, response.json()["code"]) == (422, "validation_error")
    assert assistant.embedder.questions == []


async def test_the_longest_question_fits_even_if_every_character_is_escaped(
    client: httpx.AsyncClient,
) -> None:
    content = json.dumps({"question": "😀" * 500}).encode()
    assert len(content) > 6000

    response = await client.post(URL, content=content, headers={"Content-Type": "application/json"})

    assert response.status_code == 200


async def _chunks(total: int) -> AsyncIterator[bytes]:
    for _ in range(total // 1024):
        yield b" " * 1024


@pytest.mark.parametrize("declared", [True, False])
async def test_a_huge_body_is_rejected(
    client: httpx.AsyncClient, assistant: FakeAssistant, declared: bool
) -> None:
    content = b" " * 17 * 1024 if declared else _chunks(17 * 1024)

    response = await client.post(URL, content=content, headers={"Content-Type": "application/json"})

    assert (response.status_code, response.json()["code"]) == (413, "request_error")
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert assistant.embedder.questions == []


# --- Failures. ---


async def test_a_failure_is_a_503_and_the_question_is_not_logged(
    client: httpx.AsyncClient, assistant: FakeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    assistant.generator.result = AssistantUnavailableError("Gemini is down")

    # Only the application's own logs: the test client also logs.
    with caplog.at_level(logging.DEBUG, logger="app"):
        response = await client.post(URL, json={"question": PRIVATE})

    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["retry-after"] == "30"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    problem = response.json()
    assert problem["code"] == "ai_unavailable"
    assert problem["detail"] == "The assistant is not available. Try again later."
    assert "FAQ assistant unavailable: Gemini is down" in caplog.text
    assert "41326541" not in caplog.text + response.text
    assert "Ana" not in caplog.text + response.text


async def test_the_api_starts_and_stays_healthy_without_the_ai_service(
    assistant: FakeAssistant,
) -> None:
    assistant.embedder.error = AssistantUnavailableError("Gemini is down")
    app = create_app(
        Settings(), cast(Database, FakeDatabase()), FakeExtractor(), assistant.adapters()
    )

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        health = await client.get("/health")
        question = await client.post(URL, json={"question": "¿Qué necesito?"})

    assert (health.status_code, question.status_code) == (200, 503)
    # The question arrived during the wait, so it did not try again.
    assert assistant.embedder.entry_calls == 1
    assert assistant.closed


# --- OpenAPI contract. ---


def test_openapi_documents_the_question_and_every_error(app: FastAPI) -> None:
    schema = app.openapi()
    operation = schema["paths"][URL]["post"]

    assert set(operation["responses"]) == {"200", "400", "413", "422", "429", "500", "503"}
    codes = {
        status: set(response["content"]["application/problem+json"]["examples"])
        for status, response in operation["responses"].items()
        if status != "200"
    }
    assert codes == {
        "400": {"request_error"},
        "413": {"request_error"},
        "422": {"validation_error"},
        "429": {"rate_limited"},
        "500": {"internal_error"},
        "503": {"ai_unavailable"},
    }
    assert "Retry-After" in operation["responses"]["429"]["headers"]
    question = schema["components"]["schemas"]["QuestionRequest"]
    assert question["additionalProperties"] is False
    assert question["examples"]
    limits = question["properties"]["question"]
    assert (limits["minLength"], limits["maxLength"]) == (1, 500)
    assert schema["components"]["schemas"]["AnswerResponse"]["examples"]
