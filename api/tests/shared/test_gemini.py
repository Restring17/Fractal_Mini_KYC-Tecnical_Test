import traceback

import httpx2
import pytest
from google.genai import errors, types
from pydantic import BaseModel, SecretStr

from app.shared.gemini import (
    GeminiUnavailableError,
    create_client,
    parse_answer,
    translate_errors,
)

PRIVATE = "my DNI is 41326541"


class Reading(BaseModel):
    value: int


def _response(
    text: str, reason: types.FinishReason | None = types.FinishReason.STOP
) -> types.GenerateContentResponse:
    content = types.Content(parts=[types.Part(text=text)])
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=content, finish_reason=reason)]
    )


def test_a_client_needs_an_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """The SDK would silently use another key from the environment."""
    monkeypatch.setenv("GOOGLE_API_KEY", "key-of-another-project")

    with pytest.raises(ValueError, match="GEMINI_API_KEY is required"):
        create_client(SecretStr(""))


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (
            errors.ClientError(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}),
            "Gemini answered with an error: 429 RESOURCE_EXHAUSTED",
        ),
        (httpx2.ConnectError("no route"), "Gemini could not be reached: ConnectError"),
        (ValueError(PRIVATE), "Gemini gave an unexpected response: ValueError"),
    ],
)
def test_translates_the_errors_of_the_sdk(error: Exception, message: str) -> None:
    with pytest.raises(GeminiUnavailableError) as raised, translate_errors():
        raise error

    assert str(raised.value) == message


def test_the_trace_never_quotes_an_unexpected_response() -> None:
    with pytest.raises(GeminiUnavailableError) as raised, translate_errors():
        raise ValueError(PRIVATE)

    assert PRIVATE not in "".join(traceback.format_exception(raised.value))


def test_timeouts_are_left_to_the_caller() -> None:
    """Each caller decides what its limit covers."""
    with pytest.raises(TimeoutError), translate_errors():
        raise TimeoutError


def test_parses_a_finished_answer() -> None:
    assert parse_answer(_response('{"value": 3}'), Reading) == Reading(value=3)


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (types.GenerateContentResponse(), "did not finish the answer: no candidates"),
        (_response('{"value": 3}', None), "did not finish the answer: no candidates"),
        (
            _response('{"value": 3}', types.FinishReason.MAX_TOKENS),
            "did not finish the answer: MAX_TOKENS",
        ),
        (_response(""), "does not match the schema"),
    ],
)
def test_rejects_an_unfinished_or_empty_answer(
    response: types.GenerateContentResponse, message: str
) -> None:
    with pytest.raises(GeminiUnavailableError, match=message):
        parse_answer(response, Reading)


def test_the_trace_never_quotes_an_invalid_answer() -> None:
    with pytest.raises(GeminiUnavailableError, match="does not match the schema") as raised:
        parse_answer(_response(f'{{"value": "{PRIVATE}"}}'), Reading)

    assert PRIVATE not in "".join(traceback.format_exception(raised.value))
