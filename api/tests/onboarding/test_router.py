import asyncio
import json
import logging
import tempfile
import time
from collections.abc import AsyncGenerator, AsyncIterator
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI

from app.main import create_app
from app.onboarding.domain.attempt import RecordedAttempt
from app.onboarding.domain.errors import (
    BlurryImageError,
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    PersistenceError,
    UnreadableDocumentNumberError,
    UnsupportedImageError,
)
from app.onboarding.domain.models import ExtractedDocument
from app.onboarding.router import get_verify_identity
from app.onboarding.uploads import MAX_DOCUMENT_BYTES
from app.shared.config import Settings
from app.shared.database import Database
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.builders import EVALUATION, attempt
from tests.onboarding.fakes import CREATED_AT, PUBLIC_ID, FakeExtractor
from tests.shared.fakes import FakeDatabase

URL = "/api/v1/verifications"
ORIGIN = "http://localhost:8080"


class StubVerifyIdentity:
    def __init__(self) -> None:
        self.calls: list[tuple[str, bytes]] = []
        self.error: Exception | None = None
        self.document: ExtractedDocument | None = None

    async def __call__(self, email: str, image: bytes) -> Any:
        self.calls.append((email, image))
        if self.error is not None:
            raise self.error
        made = attempt(email, self.document) if self.document else attempt(email)
        return RecordedAttempt(made, PUBLIC_ID, CREATED_AT)


@pytest.fixture
def verify() -> StubVerifyIdentity:
    return StubVerifyIdentity()


@pytest.fixture
def app(verify: StubVerifyIdentity) -> FastAPI:
    app = create_app(
        Settings(allowed_origins=(ORIGIN,)),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
    app.dependency_overrides[get_verify_identity] = lambda: verify
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
    ) as client:
        yield client


async def _submit(
    client: httpx.AsyncClient, email: str = "ana@example.com", document: bytes = b"image"
) -> httpx.Response:
    return await client.post(URL, data={"email": email}, files={"document": ("dni.jpg", document)})


def _assert_problem(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    body: dict[str, Any] = response.json()
    assert (body["status"], body["code"]) == (status, code)
    return body


async def test_a_recorded_attempt_is_returned_in_full(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    response = await _submit(client)

    assert response.status_code == 201
    assert verify.calls == [("ana@example.com", b"image")]
    assert response.json() == {
        "id": PUBLIC_ID,
        "email": "ana@example.com",
        "status": "IN_REVIEW",
        "reason": "FLAGGED",
        "score": 80,
        "checks": [
            {"type": "CHECK_DIGIT", "passed": True, "points": 35, "maxPoints": 35},
            {"type": "NAME", "passed": True, "points": 30, "maxPoints": 30},
            {"type": "FACE", "passed": False, "points": 0, "maxPoints": 20},
            {"type": "SHARPNESS", "passed": True, "points": 15, "maxPoints": 15},
        ],
        "flags": ["EMAIL_MISMATCH", "DOCUMENT_EXPIRED"],
        "document": {
            "fullName": "ANA QUISPE",
            "dni": "41326541",
            "checkDigit": "5",
            "birthDate": "1990-01-31",
            "expiryDate": "2099-01-31",
        },
        "createdAt": "2026-11-29T15:30:00.250000Z",
    }
    assert EVALUATION.score == 80


async def test_unread_fields_are_null(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    verify.document = ExtractedDocument(full_name="", dni="41326541")

    response = await _submit(client)

    assert response.json()["document"] == {
        "fullName": "",
        "dni": "41326541",
        "checkDigit": None,
        "birthDate": None,
        "expiryDate": None,
    }


async def test_the_email_is_trimmed_and_lower_cased(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    await _submit(client, email="  Ana@Example.COM ")

    assert verify.calls[0][0] == "ana@example.com"


@pytest.mark.parametrize(
    "email",
    [
        "ana",
        "ana@localhost",
        "ana@@example.com",
        "Ana <ana@example.com>",
        "a\n@example.com",
        f"{'a' * 60}@{'b' * 60}.{'c' * 60}.{'d' * 60}.{'e' * 20}.com",
    ],
)
async def test_a_malformed_email_is_rejected(
    client: httpx.AsyncClient, verify: StubVerifyIdentity, email: str
) -> None:
    body = _assert_problem(await _submit(client, email=email), 422, "validation_error")

    assert body["errors"] == [{"field": "email", "message": "The email address is not valid"}]
    assert verify.calls == []


async def test_missing_fields_are_reported(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    no_email = await client.post(URL, files={"document": ("dni.jpg", b"image")})
    no_document = await client.post(URL, data={"email": "ana@example.com"})
    nothing = await client.post(URL)
    text = await client.post(URL, data={"email": "ana@example.com", "document": "text"})

    fields = [
        [e["field"] for e in _assert_problem(r, 422, "validation_error")["errors"]]
        for r in (no_email, no_document, nothing, text)
    ]
    assert fields == [["email"], ["document"], ["email", "document"], ["document"]]
    assert verify.calls == []


async def test_a_malformed_multipart_body_is_a_request_error(client: httpx.AsyncClient) -> None:
    response = await client.post(
        URL, content=b"not multipart", headers={"Content-Type": "multipart/form-data"}
    )

    _assert_problem(response, 400, "request_error")


async def test_a_file_of_exactly_5_mb_is_accepted_without_touching_the_disk(
    client: httpx.AsyncClient, verify: StubVerifyIdentity, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Starlette moves uploads over 1 MB to a temporary file by default (RF-REG-06)."""

    def fail(*_: object, **__: object) -> None:
        raise AssertionError("The upload was written to disk")

    monkeypatch.setattr(tempfile, "TemporaryFile", fail)
    document = b"x" * MAX_DOCUMENT_BYTES

    response = await _submit(client, document=document)

    assert MAX_DOCUMENT_BYTES == 5 * 1024 * 1024
    assert response.status_code == 201
    assert verify.calls[0][1] == document


async def test_one_byte_over_5_mb_is_too_large(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    response = await _submit(client, document=b"x" * (MAX_DOCUMENT_BYTES + 1))

    _assert_problem(response, 413, "file_too_large")
    assert verify.calls == []


def _multipart_parts() -> tuple[bytes, dict[str, str]]:
    head = b'--x\r\nContent-Disposition: form-data; name="document"; filename="dni.jpg"\r\n\r\n'
    return head, {"Content-Type": "multipart/form-data; boundary=x"}


async def test_a_declared_oversized_body_is_rejected_without_reading_it(
    app: FastAPI, verify: StubVerifyIdentity
) -> None:
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        raise AssertionError("The body was read")

    async def send(message: Any) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": URL,
        "raw_path": URL.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=x"),
            (b"content-length", b"50000000"),
        ],
    }
    await app(scope, receive, send)

    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"])["code"] == "file_too_large"
    assert verify.calls == []


async def test_a_body_without_a_declared_size_is_cut_at_the_limit(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    head, headers = _multipart_parts()
    chunk = b"x" * (1024 * 1024)
    sent = 0

    async def endless() -> AsyncIterator[bytes]:
        nonlocal sent
        yield head
        for _ in range(50):
            sent += 1
            yield chunk

    response = await client.post(URL, content=endless(), headers=headers)

    _assert_problem(response, 413, "file_too_large")
    assert sent <= 6
    assert verify.calls == []


async def test_an_invalid_content_length_is_not_trusted(client: httpx.AsyncClient) -> None:
    head, headers = _multipart_parts()
    body = head + b"x" * (MAX_DOCUMENT_BYTES * 2)

    response = await client.post(URL, content=body, headers=headers | {"Content-Length": "abc"})

    _assert_problem(response, 413, "file_too_large")


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (UnsupportedImageError("x"), 415, "unsupported_format"),
        (BlurryImageError("x"), 422, "blurry_image"),
        (DocumentNotRecognizedError("x"), 422, "document_not_recognized"),
        (UnreadableDocumentNumberError("x"), 422, "unreadable_document_number"),
        (ExtractionUnavailableError("x"), 503, "ai_unavailable"),
        (PersistenceError("SELECT secret"), 500, "internal_error"),
    ],
)
async def test_each_failure_has_its_own_code(
    client: httpx.AsyncClient,
    verify: StubVerifyIdentity,
    error: Exception,
    status: int,
    code: str,
) -> None:
    verify.error = error

    response = await _submit(client)

    body = _assert_problem(response, status, code)
    assert str(error) not in body["detail"].split()
    assert "SELECT" not in response.text


async def test_the_browser_can_read_when_to_retry(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    verify.error = ExtractionUnavailableError("timeout")

    response = await _submit(client)

    assert response.headers["retry-after"] == "30"
    exposed = response.headers["access-control-expose-headers"].split(", ")
    assert set(exposed) == {"X-Request-ID", "Retry-After"}


async def test_only_an_unavailable_ai_asks_to_retry_later(
    client: httpx.AsyncClient, verify: StubVerifyIdentity
) -> None:
    verify.error = BlurryImageError()

    assert "retry-after" not in (await _submit(client)).headers


async def test_the_cause_of_an_unavailable_ai_is_logged(
    client: httpx.AsyncClient, verify: StubVerifyIdentity, caplog: pytest.LogCaptureFixture
) -> None:
    verify.error = ExtractionUnavailableError("Gemini answered with an error: 404 NOT_FOUND")

    await _submit(client)

    [record] = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert record.name.startswith("app.")
    assert "404 NOT_FOUND" in record.getMessage()


async def test_the_submission_is_not_logged(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.DEBUG):
        await _submit(client, email="ana@example.com")

    own = [r.getMessage() for r in caplog.records if r.name.startswith("app")]
    assert len(own) == 1
    assert "ana" not in own[0]


async def test_openapi_documents_the_contract(client: httpx.AsyncClient) -> None:
    schema = (await client.get("/openapi.json")).json()

    responses = schema["paths"][URL]["post"]["responses"]
    assert set(responses) == {"201", "400", "413", "415", "422", "429", "500", "503"}
    codes = {
        name
        for status, response in responses.items()
        if status != "201"
        for name in response["content"]["application/problem+json"]["examples"]
    }
    assert codes == {
        "request_error",
        "file_too_large",
        "unsupported_format",
        "validation_error",
        "blurry_image",
        "document_not_recognized",
        "unreadable_document_number",
        "rate_limited",
        "internal_error",
        "ai_unavailable",
    }
    for status, response in responses.items():
        if status != "201":
            # Only the real media type, without FastAPI's default 422.
            [content] = response["content"].values()
            assert content["schema"]["title"] == "ProblemDetails"
            for code, example in content["examples"].items():
                assert example["value"]["code"] == code
                assert example["value"]["status"] == int(status)
    retry_after = responses["429"]["headers"]["Retry-After"]
    assert retry_after["schema"] == {"type": "integer", "minimum": 1}
    validation = responses["422"]["content"]["application/problem+json"]["examples"]
    assert validation["validation_error"]["value"]["errors"][0]["field"] == "email"
    assert "errors" not in validation["blurry_image"]["value"]
    assert "#/$defs" not in json.dumps(schema)
    result = schema["components"]["schemas"]["VerificationResponse"]
    assert result["examples"][0]["status"] == "VERIFIED"


async def test_image_work_is_limited_to_protect_the_memory(app: FastAPI) -> None:
    """Each 25 MP image takes about 170 MB while it is inspected."""
    running = peak = 0

    def work() -> None:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        time.sleep(0.02)
        running -= 1

    async with app.router.lifespan_context(app):
        await asyncio.gather(*(asyncio.to_thread(work) for _ in range(12)))

    assert 1 < peak <= 3
