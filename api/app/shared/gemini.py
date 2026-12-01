"""What every Gemini adapter shares: the client, the error messages and the answer checks."""

from collections.abc import Generator
from contextlib import contextmanager

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, SecretStr, ValidationError


class GeminiUnavailableError(Exception):
    """Gemini failed. The message names the cause and never quotes what was sent or received."""


def create_client(api_key: SecretStr) -> genai.Client:
    """Create a client. The SDK does not retry by default, which protects the quota."""
    key = api_key.get_secret_value()
    if not key:
        # Without this check, the SDK would look for another key in the environment.
        raise ValueError("GEMINI_API_KEY is required")
    return genai.Client(api_key=key)


@contextmanager
def translate_errors() -> Generator[None]:
    """Turn the SDK's errors into `GeminiUnavailableError`. Timeouts are left to the caller."""
    try:
        yield
    except errors.APIError as error:
        raise GeminiUnavailableError(
            f"Gemini answered with an error: {error.code} {error.status}"
        ) from error
    except httpx2.HTTPError as error:
        raise GeminiUnavailableError(
            f"Gemini could not be reached: {type(error).__name__}"
        ) from error
    except ValueError as error:
        # Not JSON, or not the structure the SDK expects. Not chained: it may quote the answer.
        raise GeminiUnavailableError(
            f"Gemini gave an unexpected response: {type(error).__name__}"
        ) from None


def parse_answer[T: BaseModel](response: types.GenerateContentResponse, schema: type[T]) -> T:
    """Validate a structured answer, which must be complete."""
    candidate = response.candidates[0] if response.candidates else None
    reason = candidate.finish_reason if candidate else None
    if reason is not types.FinishReason.STOP:
        raise GeminiUnavailableError(
            f"Gemini did not finish the answer: {reason.value if reason else 'no candidates'}"
        )
    try:
        return schema.model_validate_json(response.text or "")
    except ValidationError:
        # Not chained: the validation error quotes the answer.
        raise GeminiUnavailableError("Gemini's answer does not match the schema") from None
