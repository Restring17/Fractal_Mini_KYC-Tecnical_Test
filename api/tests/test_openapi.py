"""T-29: every endpoint is documented with true examples and its error responses (RNF-05)."""

import tomllib
from collections.abc import AsyncGenerator, Iterator
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from app.faq_chat.schemas import AnswerResponse
from app.faq_chat.service import NO_INFORMATION
from app.main import create_app
from app.onboarding.domain.checks import default_checks
from app.onboarding.domain.evaluation import StatusThresholds, evaluate_attempt
from app.onboarding.domain.models import (
    AttemptContext,
    ExtractedDocument,
    ImageAnalysis,
    Reading,
)
from app.onboarding.schemas import (
    AttemptDetailResponse,
    AttemptPageResponse,
    VerificationResponse,
)
from app.shared.config import Settings
from app.shared.database import Database
from app.shared.health import HealthResponse
from app.shared.problems import ProblemDetails
from tests.faq_chat.fakes import FakeAssistant
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase

VERIFICATIONS = "/api/v1/verifications"
DETAIL = "/api/v1/verifications/{publicId}"
QUESTIONS = "/api/v1/faq/questions"

# The model of each JSON answer that is not a Problem Details. A new endpoint must be added here.
MODELS: dict[tuple[str, str, str], type[BaseModel]] = {
    ("get", "/health", "200"): HealthResponse,
    ("get", "/health", "503"): HealthResponse,
    ("post", VERIFICATIONS, "201"): VerificationResponse,
    ("get", VERIFICATIONS, "200"): AttemptPageResponse,
    ("get", DETAIL, "200"): AttemptDetailResponse,
    ("post", QUESTIONS, "200"): AnswerResponse,
}


@pytest.fixture
def app() -> FastAPI:
    return create_app(
        Settings(),
        cast(Database, FakeDatabase()),
        FakeExtractor(),
        FakeAssistant().adapters(),
    )


def test_the_version_is_the_one_of_the_package(app: FastAPI) -> None:
    pyproject = Path(__file__).parents[1] / "pyproject.toml"
    package = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]

    assert app.openapi()["info"]["version"] == package["version"] == "1.0.0"


@pytest.fixture
def schema(app: FastAPI) -> dict[str, Any]:
    return app.openapi()


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client


def _operations(schema: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any]]]:
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            yield method, path, operation


def _examples(content: dict[str, Any]) -> dict[str, Any]:
    return {name: example["value"] for name, example in content.get("examples", {}).items()}


def _response_examples(
    schema: dict[str, Any], method: str, path: str, status: str
) -> dict[str, Any]:
    response = schema["paths"][path][method]["responses"][status]
    return _examples(response["content"]["application/json"])


def test_every_endpoint_and_tag_is_described(schema: dict[str, Any]) -> None:
    described = {tag["name"] for tag in schema["tags"] if tag["description"]}
    for method, path, operation in _operations(schema):
        assert operation["summary"], (method, path)
        assert operation["description"], (method, path)
        assert set(operation["tags"]) <= described, (method, path)


def test_every_response_has_its_own_description_and_valid_examples(
    schema: dict[str, Any],
) -> None:
    checked: set[tuple[str, str, str]] = set()
    for method, path, operation in _operations(schema):
        for status, response in operation["responses"].items():
            key = (method, path, status)
            assert response["description"] != "Successful Response", key
            [(media_type, content)] = response["content"].items()
            assert content["schema"], key
            examples = _examples(content)
            assert examples, key
            if media_type == "application/problem+json":
                model: type[BaseModel] = ProblemDetails
            else:
                model = MODELS[key]
                checked.add(key)
            for name, value in examples.items():
                # Also fails with a missing or an unknown field, which Pydantic could accept.
                again = model.model_validate(value).model_dump(
                    mode="json", by_alias=True, exclude_unset=True
                )
                assert again == value, (key, name)
                required = {
                    field.alias or field_name
                    for field_name, field in model.model_fields.items()
                    if field.is_required()
                }
                assert required <= set(value), (key, name)
    assert checked == set(MODELS)


def test_every_input_has_a_description_and_an_example(schema: dict[str, Any]) -> None:
    for method, path, operation in _operations(schema):
        for parameter in operation.get("parameters", []):
            key = (method, path, parameter["name"])
            assert parameter.get("description"), key
            assert "example" in parameter or parameter["schema"].get("examples"), key

    form = schema["components"]["schemas"]["Body_create_verification_api_v1_verifications_post"]
    assert form["properties"]["email"]["examples"] == ["ana@example.com"]
    # A file has no text example: its description gives the formats and the size.
    assert "JPG or PNG, 5 MB" in form["properties"]["document"]["description"]
    question = schema["components"]["schemas"]["QuestionRequest"]
    assert question["examples"]
    assert question["properties"]["question"]["description"]


def test_the_optional_filters_are_not_filled_in_by_default(schema: dict[str, Any]) -> None:
    """Swagger UI copies `example` into "Try it out", and the list would look empty."""
    parameters = {p["name"]: p for p in schema["paths"][VERIFICATIONS]["get"]["parameters"]}

    for name in ("status", "q"):
        assert not parameters[name]["required"]
        assert "example" not in parameters[name]
        assert "examples" not in parameters[name]


def test_the_submission_shows_the_three_statuses(schema: dict[str, Any]) -> None:
    examples = _response_examples(schema, "post", VERIFICATIONS, "201")

    statuses = [example["status"] for example in examples.values()]
    assert statuses == ["VERIFIED", "IN_REVIEW", "REJECTED"]


def test_the_examples_of_attempts_are_what_the_rules_decide(schema: dict[str, Any]) -> None:
    submitted = _response_examples(schema, "post", VERIFICATIONS, "201")
    detail = _response_examples(schema, "get", DETAIL, "200")

    assert (len(submitted), len(detail)) == (3, 1)
    for name, example in [*submitted.items(), *detail.items()]:
        read = example["document"]
        document = ExtractedDocument(
            full_name=read["fullName"],
            dni=read["dni"],
            check_digit=read["checkDigit"],
            birth_date=date.fromisoformat(read["birthDate"]),
            expiry_date=date.fromisoformat(read["expiryDate"]),
        )
        result = evaluate_attempt(
            Reading(document, ImageAnalysis(sharpness=500, face_detected=True)),
            AttemptContext(
                email=example["email"],
                attempt_date=datetime.fromisoformat(example["createdAt"]).date(),
                previous_emails=frozenset(),
            ),
            checks=default_checks(Settings().sharpness_optimal),
            thresholds=StatusThresholds(),
        )
        assert example["status"] == result.status, name
        assert example["reason"] == result.reason, name
        assert example["score"] == result.score, name
        assert example["flags"] == list(result.flags), name
        assert example["checks"] == [
            {
                "type": check.check_type,
                "passed": check.passed,
                "points": check.points,
                "maxPoints": check.max_points,
            }
            for check in result.checks
        ], name


def test_the_assistant_shows_an_answer_and_the_fixed_text_without_information(
    schema: dict[str, Any],
) -> None:
    answered, unanswered = _response_examples(schema, "post", QUESTIONS, "200").values()

    assert answered["answered"] is True
    assert answered["sources"]
    assert unanswered == {
        "answered": False,
        "answer": NO_INFORMATION.answer,
        "sources": [],
    }


@pytest.mark.parametrize(
    ("method", "path", "request_args"),
    [
        (
            "post",
            VERIFICATIONS,
            {
                "url": VERIFICATIONS,
                "data": {"email": "ana"},
                "files": {"document": ("dni.jpg", b"image")},
            },
        ),
        ("get", VERIFICATIONS, {"url": f"{VERIFICATIONS}?q=ana"}),
        ("get", DETAIL, {"url": f"{VERIFICATIONS}/123"}),
        ("post", QUESTIONS, {"url": QUESTIONS, "json": {"question": " "}}),
    ],
)
async def test_the_validation_example_is_a_real_answer_of_that_endpoint(
    client: httpx.AsyncClient,
    schema: dict[str, Any],
    method: str,
    path: str,
    request_args: dict[str, Any],
) -> None:
    response = await client.request(method, **request_args)

    assert response.status_code == 422
    documented = schema["paths"][path][method]["responses"]["422"]["content"]
    example = documented["application/problem+json"]["examples"]["validation_error"]["value"]
    sent = response.json()
    assert example["errors"] == sent["errors"]
    assert {**sent, "requestId": ""} == {**example, "requestId": ""}


def test_retry_after_is_documented_only_where_it_is_sent(schema: dict[str, Any]) -> None:
    documented = {
        (method, path, status)
        for method, path, operation in _operations(schema)
        for status, response in operation["responses"].items()
        if "Retry-After" in response.get("headers", {})
    }

    assert documented == {
        (method, path, status)
        for method, path in (("post", VERIFICATIONS), ("post", QUESTIONS))
        for status in ("429", "503")
    }
