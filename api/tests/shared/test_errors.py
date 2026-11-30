import logging
from collections.abc import AsyncGenerator
from typing import Annotated, Any, cast

import httpx
import pytest
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from starlette.types import Message

from app.main import create_app
from app.shared.config import Settings
from app.shared.database import Database
from app.shared.logs import request_id_var
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase

ORIGIN = "http://localhost:8080"
SECRET = "ana@example.com 12345678 SELECT * FROM customer /app/secret.py"


class Question(BaseModel):
    question: Annotated[str, Field(max_length=5)]
    tags: list[int] = []


def _add_test_routes(app: FastAPI) -> None:
    @app.get("/boom")
    async def boom() -> None:  # pyright: ignore[reportUnusedFunction]
        raise RuntimeError(SECRET)

    @app.get("/broken-stream")
    async def broken_stream() -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        async def body() -> AsyncGenerator[bytes]:
            yield b"first"
            raise RuntimeError(SECRET)

        return StreamingResponse(body())

    @app.get("/invalid-answer", response_model=Question)
    async def invalid_answer() -> Any:  # pyright: ignore[reportUnusedFunction]
        return {"question": SECRET}

    @app.get("/search")
    async def search(  # pyright: ignore[reportUnusedFunction]
        page: Annotated[int, Query(ge=1)], q: str = ""
    ) -> None:
        return None

    @app.post("/questions")
    async def ask(body: Question) -> None:  # pyright: ignore[reportUnusedFunction]
        return None

    @app.get("/teapot")
    async def teapot() -> None:  # pyright: ignore[reportUnusedFunction]
        raise HTTPException(418, detail=SECRET, headers={"Retry-After": "5"})

    @app.get("/request-id")
    async def read_request_id() -> str | None:  # pyright: ignore[reportUnusedFunction]
        return request_id_var.get()


@pytest.fixture
async def client() -> AsyncGenerator[httpx.AsyncClient]:
    app = create_app(
        Settings(allowed_origins=(ORIGIN,)),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
    _add_test_routes(app)
    # With the default `raise_app_exceptions=True`, a test fails if an error leaves the app,
    # where Uvicorn would log it and answer without the CORS headers.
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
    ) as client:
        yield client


def _problem(response: httpx.Response) -> dict[str, Any]:
    """Check what every error shares and return its body."""
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    body: dict[str, Any] = response.json()
    assert body["type"] == "about:blank"
    assert body["status"] == response.status_code
    assert body["title"]
    assert body["detail"]
    assert body["requestId"] == response.headers["x-request-id"]
    return body


@pytest.mark.parametrize("path", ["/boom", "/invalid-answer"])
async def test_an_unexpected_error_is_a_controlled_500(
    client: httpx.AsyncClient, path: str
) -> None:
    response = await client.get(path)

    body = _problem(response)
    assert response.status_code == 500
    assert body == {
        "type": "about:blank",
        "title": "Internal Server Error",
        "status": 500,
        "detail": "An unexpected error occurred. Quote the request ID to report it.",
        "code": "internal_error",
        "requestId": response.headers["x-request-id"],
    }


async def test_an_unexpected_error_is_logged_with_its_stack(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    await client.get("/boom")

    [record] = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert record.name.startswith("app.")
    assert record.exc_info is not None
    assert record.exc_info[0] is RuntimeError
    assert SECRET not in record.getMessage()


async def test_an_error_after_the_response_started_closes_the_connection(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    # A second response cannot be sent: the server must cut the connection.
    with pytest.raises(RuntimeError):
        await client.get("/broken-stream")

    assert [r.levelno for r in caplog.records].count(logging.ERROR) == 1


async def test_an_unknown_path_is_not_found(client: httpx.AsyncClient) -> None:
    response = await client.get("/missing")

    assert response.status_code == 404
    assert _problem(response)["code"] == "not_found"


async def test_a_wrong_method_keeps_the_allow_header(client: httpx.AsyncClient) -> None:
    response = await client.post("/health")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"
    assert _problem(response)["code"] == "method_not_allowed"


async def test_any_other_http_error_hides_its_detail(client: httpx.AsyncClient) -> None:
    response = await client.get("/teapot")

    body = _problem(response)
    assert response.status_code == 418
    assert body["code"] == "request_error"
    assert body["title"] == "I'm a Teapot"
    assert response.headers["retry-after"] == "5"
    assert SECRET not in response.text


async def test_an_invalid_parameter_names_its_field(client: httpx.AsyncClient) -> None:
    response = await client.get("/search", params={"page": "0"})

    body = _problem(response)
    assert response.status_code == 422
    assert body["code"] == "validation_error"
    assert body["errors"] == [
        {"field": "page", "message": "Input should be greater than or equal to 1"}
    ]


async def test_every_invalid_field_is_listed(client: httpx.AsyncClient) -> None:
    response = await client.post("/questions", json={"question": "too long", "tags": "x"})

    assert [e["field"] for e in _problem(response)["errors"]] == ["question", "tags"]


async def test_a_validation_error_does_not_repeat_the_input(client: httpx.AsyncClient) -> None:
    response = await client.post("/questions", json={"question": SECRET})

    assert [e["field"] for e in _problem(response)["errors"]] == ["question"]
    assert "ana@example.com" not in response.text


async def test_a_nested_field_is_named_with_its_path(client: httpx.AsyncClient) -> None:
    response = await client.post("/questions", json={"question": "a", "tags": [1, "x"]})

    assert [e["field"] for e in _problem(response)["errors"]] == ["tags.1"]


@pytest.mark.parametrize("content", ["", "{not json"])
async def test_a_body_that_cannot_be_read_is_reported_as_body(
    client: httpx.AsyncClient, content: str
) -> None:
    response = await client.post(
        "/questions", content=content, headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert [e["field"] for e in _problem(response)["errors"]] == ["body"]


async def test_the_request_id_is_available_while_handling_the_request(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get("/request-id")

    assert response.json() == response.headers["x-request-id"]
    assert request_id_var.get() is None


async def test_each_request_gets_its_own_id_and_the_client_cannot_choose_it(
    client: httpx.AsyncClient,
) -> None:
    headers = {"X-Request-ID": "chosen-by-the-client"}
    first = await client.get("/health", headers=headers)
    second = await client.get("/health", headers=headers)

    ids = {first.headers["x-request-id"], second.headers["x-request-id"]}
    assert len(ids) == 2
    assert "chosen-by-the-client" not in ids


async def test_startup_and_shutdown_pass_through_the_middleware() -> None:
    # The other tests send HTTP requests only; the server also sends lifespan events.
    database = FakeDatabase()
    app = create_app(
        Settings(),
        cast(Database, database),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
    incoming = iter(["lifespan.startup", "lifespan.shutdown"])
    sent: list[str] = []

    async def receive() -> Message:
        return {"type": next(incoming)}

    async def send(message: Message) -> None:
        sent.append(message["type"])

    await app({"type": "lifespan", "asgi": {"version": "3.0"}, "state": {}}, receive, send)

    assert sent == ["lifespan.startup.complete", "lifespan.shutdown.complete"]
    assert database.closed


async def test_the_browser_can_read_the_request_id(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")

    assert response.headers["access-control-expose-headers"].startswith("X-Request-ID")


@pytest.mark.parametrize(("path", "status"), [("/health", 200), ("/boom", 500), ("/none", 404)])
async def test_each_request_is_logged_once(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture, path: str, status: int
) -> None:
    with caplog.at_level(logging.INFO, logger="app"):
        await client.get(path)

    [message] = [r.getMessage() for r in caplog.records if r.levelno == logging.INFO]
    assert message.startswith(f"GET {path} {status} ")


async def test_the_query_string_is_not_logged(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG, logger="app"):
        await client.get("/search", params={"page": "1", "q": "ana@example.com"})

    assert "GET /search 200" in caplog.text
    assert "ana" not in caplog.text
