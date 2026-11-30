"""T-21: the read endpoints of the operator view."""

import logging
from collections.abc import AsyncGenerator
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI

from app.main import create_app
from app.onboarding.domain.errors import AttemptNotFoundError, PersistenceError
from app.onboarding.domain.evaluation import AttemptStatus
from app.onboarding.domain.history import AttemptDetail, AttemptPage
from app.onboarding.router import get_attempt_detail, get_list_attempts
from app.shared.config import Settings
from app.shared.database import Database
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.builders import DETAIL, OTHER_SUMMARY, SUMMARY
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase

URL = "/api/v1/verifications"
DETAIL_URL = f"{URL}/{DETAIL.public_id}"
ORIGIN = "http://localhost:8080"

SUMMARY_JSON = {
    "id": "0f8fad5b-d9cb-469f-a165-70867728950e",
    "createdAt": "2026-11-29T15:30:00.250000Z",
    "email": "ana@example.com",
    "fullName": "ANA QUISPE",
    "dni": "41326541",
    "score": 80,
    "status": "IN_REVIEW",
    "flagCount": 2,
}
OTHER_SUMMARY_JSON = {
    "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "createdAt": "2026-11-28T09:00:00Z",
    "email": "a.quispe@example.com",
    "fullName": "ANA QUISPE",
    "dni": "41326541",
    "score": 100,
    "status": "VERIFIED",
    "flagCount": 0,
}


class StubListAttempts:
    def __init__(self) -> None:
        self.calls: list[tuple[AttemptStatus | None, str | None, int]] = []
        self.result: AttemptPage | Exception = AttemptPage((SUMMARY, OTHER_SUMMARY), total=46)

    async def __call__(
        self, *, status: AttemptStatus | None, search: str | None, page: int
    ) -> AttemptPage:
        self.calls.append((status, search, page))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class StubGetAttemptDetail:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.result: AttemptDetail | Exception = DETAIL

    async def __call__(self, public_id: str) -> AttemptDetail:
        self.calls.append(public_id)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture
def attempts() -> StubListAttempts:
    return StubListAttempts()


@pytest.fixture
def detail() -> StubGetAttemptDetail:
    return StubGetAttemptDetail()


@pytest.fixture
def app(attempts: StubListAttempts, detail: StubGetAttemptDetail) -> FastAPI:
    app = create_app(
        Settings(allowed_origins=(ORIGIN,)),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )
    app.dependency_overrides[get_list_attempts] = lambda: attempts
    app.dependency_overrides[get_attempt_detail] = lambda: detail
    return app


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
    ) as client:
        yield client


def _assert_problem(response: httpx.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status
    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    body: dict[str, Any] = response.json()
    assert (body["status"], body["code"]) == (status, code)
    return body


# --- GET /verifications -----------------------------------------------------------------------


async def test_a_page_has_its_attempts_and_the_total(
    client: httpx.AsyncClient, attempts: StubListAttempts
) -> None:
    response = await client.get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "items": [SUMMARY_JSON, OTHER_SUMMARY_JSON],
        "page": 1,
        "pageSize": 20,
        "total": 46,
    }
    assert attempts.calls == [(None, None, 1)]


async def test_a_page_without_attempts_is_not_an_error(
    client: httpx.AsyncClient, attempts: StubListAttempts
) -> None:
    attempts.result = AttemptPage((), total=46)

    response = await client.get(URL, params={"page": 10_000})

    assert response.status_code == 200
    assert response.json() == {"items": [], "page": 10_000, "pageSize": 20, "total": 46}
    assert attempts.calls == [(None, None, 10_000)]


@pytest.mark.parametrize("status", list(AttemptStatus))
async def test_every_filter_reaches_the_use_case(
    client: httpx.AsyncClient, attempts: StubListAttempts, status: AttemptStatus
) -> None:
    await client.get(URL, params={"status": status.value, "q": "41326541", "page": 3})

    assert attempts.calls == [(status, "41326541", 3)]


@pytest.mark.parametrize(
    ("q", "search"),
    [
        (" 41326541 ", "41326541"),
        (" Ana@Example.COM ", "ana@example.com"),
        ("JOSÉ@example.com", "josé@example.com"),
    ],
)
async def test_the_search_is_normalised_like_the_submitted_email(
    client: httpx.AsyncClient, attempts: StubListAttempts, q: str, search: str
) -> None:
    await client.get(URL, params={"q": q})

    assert attempts.calls == [(None, search, 1)]


@pytest.mark.parametrize(
    "q",
    [
        "",
        "   ",
        "4132654",
        "413265410",
        "4132 6541",
        "41326541-5",
        "٤١٣٢٦٥٤١",  # Arabic-Indic digits
        "quispe",
        "quispe@",
        "Ana <quispe@example.com>",
        "%",
        "41326541\x00",
    ],
)
async def test_a_search_that_is_not_a_dni_or_an_email_is_rejected(
    client: httpx.AsyncClient, attempts: StubListAttempts, q: str
) -> None:
    response = await client.get(URL, params={"q": q})

    # The whole list: it proves that the value is not repeated.
    assert _assert_problem(response, 422, "validation_error")["errors"] == [
        {"field": "q", "message": "The search must be an 8-digit DNI or an email address"}
    ]
    assert attempts.calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "APPROVED"),
        ("status", "verified"),
        ("status", ""),
        ("page", "0"),
        ("page", "-1"),
        ("page", "10001"),
        ("page", str(10**30)),
        ("page", "1.5"),
        ("page", "abc"),
        ("page", ""),
    ],
)
async def test_an_invalid_filter_or_page_is_rejected(
    client: httpx.AsyncClient, attempts: StubListAttempts, field: str, value: str
) -> None:
    response = await client.get(URL, params={field: value})

    body = _assert_problem(response, 422, "validation_error")
    assert [error["field"] for error in body["errors"]] == [field]
    assert attempts.calls == []


# --- GET /verifications/{publicId} ------------------------------------------------------------


async def test_the_detail_is_the_recorded_attempt_and_the_other_ones(
    client: httpx.AsyncClient, detail: StubGetAttemptDetail
) -> None:
    response = await client.get(DETAIL_URL)

    assert response.status_code == 200
    assert response.json() == {
        "id": "0f8fad5b-d9cb-469f-a165-70867728950e",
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
        "otherAttempts": [OTHER_SUMMARY_JSON],
    }
    assert detail.calls == [DETAIL.public_id]


@pytest.mark.parametrize("public_id", [DETAIL.public_id.upper(), DETAIL.public_id.replace("-", "")])
async def test_any_form_of_the_id_finds_the_same_attempt(
    client: httpx.AsyncClient, detail: StubGetAttemptDetail, public_id: str
) -> None:
    response = await client.get(f"{URL}/{public_id}")

    assert response.status_code == 200
    assert detail.calls == [DETAIL.public_id]


@pytest.mark.parametrize("public_id", ["1", "abc", f"{DETAIL.public_id}0", "41326541"])
async def test_an_id_that_is_not_a_uuid_is_rejected(
    client: httpx.AsyncClient, detail: StubGetAttemptDetail, public_id: str
) -> None:
    body = _assert_problem(await client.get(f"{URL}/{public_id}"), 422, "validation_error")

    assert [error["field"] for error in body["errors"]] == ["publicId"]
    assert detail.calls == []


async def test_an_unknown_attempt_is_not_found(
    client: httpx.AsyncClient, detail: StubGetAttemptDetail
) -> None:
    detail.result = AttemptNotFoundError()

    _assert_problem(await client.get(DETAIL_URL), 404, "not_found")
    assert detail.calls == [DETAIL.public_id]  # the route exists: it was not the framework's 404


# --- Both -------------------------------------------------------------------------------------


@pytest.mark.parametrize("url", [URL, DETAIL_URL])
async def test_personal_data_is_not_cached(client: httpx.AsyncClient, url: str) -> None:
    response = await client.get(url)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["access-control-allow-origin"] == ORIGIN


@pytest.mark.parametrize("url", [URL, DETAIL_URL])
async def test_a_failed_query_shows_no_details(
    client: httpx.AsyncClient,
    attempts: StubListAttempts,
    detail: StubGetAttemptDetail,
    url: str,
) -> None:
    attempts.result = detail.result = PersistenceError("SELECT secret")

    response = await client.get(url)

    _assert_problem(response, 500, "internal_error")
    assert "secret" not in response.text


@pytest.mark.parametrize("q", ["41326541", "quispe@example.com", "quispe"])
async def test_the_search_is_not_logged(
    client: httpx.AsyncClient, caplog: pytest.LogCaptureFixture, q: str
) -> None:
    with caplog.at_level(logging.DEBUG):
        await client.get(URL, params={"q": q})

    own = [r.getMessage() for r in caplog.records if r.name.startswith("app")]
    assert len(own) == 1
    assert URL in own[0]
    assert q not in own[0]
    assert "q=" not in own[0]  # in the URL, the `@` of an email is encoded


async def test_openapi_documents_the_errors_of_each_endpoint(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/openapi.json")).json()["paths"]
    operations = {
        "list": paths[URL]["get"],
        "detail": paths[f"{URL}/{{publicId}}"]["get"],
        "submit": paths[URL]["post"],
    }

    codes = {
        name: {
            int(status): set(response["content"]["application/problem+json"]["examples"])
            for status, response in operation["responses"].items()
            if int(status) >= 400
        }
        for name, operation in operations.items()
    }
    errors = {422: {"validation_error"}, 500: {"internal_error"}}
    assert codes["list"] == errors
    assert codes["detail"] == errors | {404: {"not_found"}}
    assert 404 not in codes["submit"]
