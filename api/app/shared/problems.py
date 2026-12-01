"""RFC 9457 Problem Details: every API error has the same shape and a stable `code`.

`code` is part of the API contract: the frontend turns it into a Spanish message (RNF-08).
The texts are fixed, so they never carry stack traces, paths, SQL or user data (RNF-13).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from http import HTTPStatus
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel
from starlette.exceptions import HTTPException

from app.shared.logs import request_id_var


class FieldError(BaseModel):
    """One invalid field. It never repeats the value that was sent."""

    field: str
    message: str


class ProblemDetails(BaseModel):
    """Body of every error response."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str
    request_id: str | None = None
    errors: list[FieldError] | None = None


@dataclass(frozen=True, slots=True)
class Problem:
    """A kind of error. Each feature defines its own next to its router."""

    status: int
    code: str
    detail: str
    # Only documents the `Retry-After` header: whoever answers must also send it.
    retry_after: bool = False


VALIDATION_ERROR = Problem(422, "validation_error", "One or more fields are missing or invalid.")
INTERNAL_ERROR = Problem(
    500, "internal_error", "An unexpected error occurred. Quote the request ID to report it."
)
NOT_FOUND = Problem(404, "not_found", "The requested resource does not exist.")
# Errors raised by the framework. Any other status uses `REQUEST_ERROR` with that status.
REQUEST_ERROR = Problem(400, "request_error", "The request could not be processed.")
_HTTP_PROBLEMS = {
    404: NOT_FOUND,
    405: Problem(405, "method_not_allowed", "This resource does not support the method."),
}

_EXAMPLE_REQUEST_ID = "8b418a37dd624a9098866a98b837c230"
_RETRY_AFTER_HEADER = {
    "Retry-After": {
        "description": "Seconds to wait before trying again.",
        "schema": {"type": "integer", "minimum": 1},
    }
}


class ProblemResponse(JSONResponse):
    media_type = "application/problem+json"


def _body(
    problem: Problem, request_id: str | None, errors: Sequence[FieldError] | None = None
) -> dict[str, Any]:
    details = ProblemDetails(
        title=HTTPStatus(problem.status).phrase,
        status=problem.status,
        detail=problem.detail,
        code=problem.code,
        request_id=request_id,
        errors=list(errors) if errors is not None else None,
    )
    return details.model_dump(by_alias=True, exclude_none=True)


def problem_response(
    problem: Problem,
    *,
    errors: Sequence[FieldError] | None = None,
    headers: Mapping[str, str] | None = None,
) -> ProblemResponse:
    """Build the response for a problem, with the ID of the current request."""
    body = _body(problem, request_id_var.get(), errors)
    return ProblemResponse(body, status_code=problem.status, headers=headers)


def problem_responses(
    *problems: Problem, invalid: FieldError | None = None
) -> dict[int | str, dict[str, Any]]:
    """Document problems in OpenAPI: one entry per status, with one example per code.

    `invalid` is the field error in the `validation_error` example: use a real one of the endpoint.
    The schema is inline because FastAPI's `model` would document `application/json`.
    """
    schema = ProblemDetails.model_json_schema(mode="serialization")
    field_error = schema.pop("$defs")["FieldError"]
    schema["properties"]["errors"]["anyOf"][0]["items"] = field_error
    responses: dict[int | str, dict[str, Any]] = {}
    for problem in problems:
        errors = [invalid] if invalid and problem is VALIDATION_ERROR else None
        response = responses.setdefault(
            problem.status,
            {
                "description": HTTPStatus(problem.status).phrase,
                "content": {ProblemResponse.media_type: {"schema": schema, "examples": {}}},
            },
        )
        response["content"][ProblemResponse.media_type]["examples"][problem.code] = {
            "summary": problem.detail,
            "value": _body(problem, _EXAMPLE_REQUEST_ID, errors),
        }
        if problem.retry_after:
            response["headers"] = _RETRY_AFTER_HEADER
    return responses


def add_problem_handlers(app: FastAPI) -> None:
    """Answer the framework's own errors with Problem Details.

    Unexpected errors are handled by `RequestContextMiddleware`.
    """
    app.add_exception_handler(HTTPException, _handle_http_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)


async def _handle_http_error(_: Request, exc: Exception) -> ProblemResponse:
    error = cast(HTTPException, exc)
    problem = _HTTP_PROBLEMS.get(error.status_code) or replace(
        REQUEST_ERROR, status=error.status_code
    )
    return problem_response(problem, headers=error.headers)


async def _handle_validation_error(_: Request, exc: Exception) -> ProblemResponse:
    errors = cast(RequestValidationError, exc).errors()
    return problem_response(VALIDATION_ERROR, errors=[_field_error(error) for error in errors])


def _field_error(error: Mapping[str, Any]) -> FieldError:
    # `loc` starts with the source ("query", "body"...). When the JSON cannot be read, the rest
    # is a position in the text, not a field.
    source, *path = error["loc"]
    if not path or error["type"] == "json_invalid":
        path = [source]
    return FieldError(field=".".join(str(part) for part in path), message=error["msg"])
