"""`DocumentExtractor` with Gemini and structured output (ADR-04)."""

import asyncio
from datetime import date
from pathlib import Path
from typing import Annotated

import cv2
import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

from app.onboarding.adapters.decoding import decode_image
from app.onboarding.domain.errors import (
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    UnreadableDocumentNumberError,
)
from app.onboarding.domain.models import ExtractedDocument

# Sent as the system instruction, apart from the image. Versions and results: PROMPTS.md, 1.1.
_PROMPT = (Path(__file__).parent / "prompts" / "dni_extraction.txt").read_text(encoding="utf-8")
_MAX_SIDE = 1600
_JPEG_QUALITY = 90
# A full answer takes about 116 tokens. A longer one is cut off and then rejected.
_MAX_OUTPUT_TOKENS = 256

# Two names and a space fit in the VARCHAR(150) column.
_NamePart = Annotated[str, StringConstraints(max_length=74)]
# [0-9] instead of \d, which also matches the digits of other alphabets.
_DniNumber = Annotated[str, StringConstraints(pattern=r"^[0-9]{8}$")]
_CheckDigit = Annotated[str, StringConstraints(pattern=r"^[0-9]$")]


class _DniReading(BaseModel):
    """The answer. Gemini receives it as a schema, and it is validated again on arrival."""

    model_config = ConfigDict(strict=True, extra="forbid")

    is_identity_document: bool
    surnames: _NamePart | None
    given_names: _NamePart | None
    dni_number: _DniNumber | None
    check_digit: _CheckDigit | None
    birth_date: date | None
    expiry_date: date | None


_CONFIG = types.GenerateContentConfig(
    system_instruction=_PROMPT,
    temperature=0,
    max_output_tokens=_MAX_OUTPUT_TOKENS,
    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
    response_mime_type="application/json",
    response_json_schema=_DniReading.model_json_schema(),
)


class GeminiDocumentExtractor:
    """Reads a DNI with one Gemini request."""

    def __init__(self, client: genai.Client, model: str, timeout_seconds: float = 15) -> None:
        self._client = client
        self._model = model
        self._timeout_seconds = timeout_seconds

    async def extract(self, content: bytes) -> ExtractedDocument:
        image = await asyncio.to_thread(_prepare_image, content)
        reading = _parse(await self._ask(image))
        if not reading.is_identity_document:
            raise DocumentNotRecognizedError("The image is not the front of a Peruvian DNI")
        if reading.dni_number is None:
            raise UnreadableDocumentNumberError("The DNI number could not be read")
        return ExtractedDocument(
            full_name=_join_name(reading.given_names, reading.surnames),
            dni=reading.dni_number,
            check_digit=reading.check_digit,
            birth_date=reading.birth_date,
            expiry_date=reading.expiry_date,
        )

    async def close(self) -> None:
        await self._client.aio.aclose()

    async def _ask(self, image: bytes) -> types.GenerateContentResponse:
        """Send one request. The SDK does not retry by default, which protects the quota."""
        try:
            # The HTTP timeout only covers each network operation; this one covers the whole call.
            async with asyncio.timeout(self._timeout_seconds):
                return await self._client.aio.models.generate_content(
                    model=self._model,
                    contents=[types.Part.from_bytes(data=image, mime_type="image/jpeg")],
                    config=_CONFIG,
                )
        except TimeoutError:
            raise ExtractionUnavailableError(
                f"Gemini did not answer within {self._timeout_seconds} s"
            ) from None
        except errors.APIError as error:
            raise ExtractionUnavailableError(
                f"Gemini answered with an error: {error.code} {error.status}"
            ) from error
        except httpx2.HTTPError as error:
            raise ExtractionUnavailableError(
                f"Gemini could not be reached: {type(error).__name__}"
            ) from error
        except ValueError as error:
            # Not JSON, or not the structure the SDK expects. Not chained: it may quote the answer.
            raise ExtractionUnavailableError(
                f"Gemini gave an unexpected response: {type(error).__name__}"
            ) from None


def _parse(response: types.GenerateContentResponse) -> _DniReading:
    candidate = response.candidates[0] if response.candidates else None
    reason = candidate.finish_reason if candidate else None
    if reason is not types.FinishReason.STOP:
        raise ExtractionUnavailableError(
            f"Gemini did not finish the answer: {reason.value if reason else 'no candidates'}"
        )
    try:
        return _DniReading.model_validate_json(response.text or "")
    except ValidationError:
        # Not chained: the validation error quotes the answer, which holds personal data.
        raise ExtractionUnavailableError("Gemini's answer does not match the schema") from None


def _join_name(*parts: str | None) -> str:
    return " ".join(word for part in parts if part for word in part.split())


def _prepare_image(content: bytes) -> bytes:
    """Shrink and re-encode the image, which also removes its metadata (such as the location)."""
    image = decode_image(content)
    height, width = image.shape[:2]
    scale = _MAX_SIDE / max(height, width)
    if scale < 1:
        size = (round(width * scale), round(height * scale))
        image = cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    _, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, _JPEG_QUALITY])
    return encoded.tobytes()
