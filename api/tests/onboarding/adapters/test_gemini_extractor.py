import asyncio
import json
import traceback
from datetime import date
from io import BytesIO
from typing import Any

import httpx2
import pytest
from PIL import Image

from app.onboarding.domain.errors import (
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    UnreadableDocumentNumberError,
    UnsupportedImageError,
)
from app.onboarding.domain.models import ExtractedDocument
from tests.onboarding.adapters.gemini import FakeGemini, recorded, recorded_with
from tests.onboarding.adapters.images import SPECIMEN, plain

# --- Request: what leaves the API. ---


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        pytest.param((3200, 2000), (1600, 1000), id="landscape"),
        pytest.param((2000, 3200), (1000, 1600), id="portrait"),
        pytest.param((1600, 900), (1600, 900), id="at-the-limit"),
        pytest.param((523, 250), (523, 250), id="small-images-are-not-enlarged"),
    ],
)
async def test_sends_a_jpeg_of_at_most_1600_px(
    size: tuple[int, int], expected: tuple[int, int]
) -> None:
    gemini = FakeGemini(recorded("specimen"))

    await gemini.extractor().extract(plain(*size, "PNG"))

    assert gemini.sent_image.format == "JPEG"
    assert gemini.sent_image.size == expected


async def test_sends_the_image_upright_and_without_metadata() -> None:
    """Phone photos carry a rotation, and sometimes the location or personal data."""
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 degrees clockwise to display.
    exif[0x010E] = "ana@example.com"  # ImageDescription
    buffer = BytesIO()
    Image.new("RGB", (300, 200)).save(buffer, format="JPEG", exif=exif)
    assert b"ana@example.com" in buffer.getvalue()
    gemini = FakeGemini(recorded("specimen"))

    await gemini.extractor().extract(buffer.getvalue())

    assert gemini.sent_image.size == (200, 300)
    assert dict(gemini.sent_image.getexif()) == {}
    assert b"ana@example.com" not in gemini.sent_bytes


async def test_sends_only_the_image_and_fixed_instructions() -> None:
    """Nothing typed by the customer reaches the model: two submissions only differ in the image."""
    first, second = FakeGemini(recorded("specimen")), FakeGemini(recorded("specimen"))

    await first.extractor().extract(SPECIMEN.read_bytes())
    await second.extractor().extract(plain(300, 200))

    assert first.sent_bytes != second.sent_bytes
    without_image = [
        {key: value for key, value in gemini.payload.items() if key != "contents"}
        for gemini in (first, second)
    ]
    assert without_image[0] == without_image[1]
    assert set(without_image[0]) == {"systemInstruction", "generationConfig"}
    assert "@" not in json.dumps(without_image[0])


async def test_limits_the_answer_to_a_strict_schema_and_few_tokens() -> None:
    gemini = FakeGemini(recorded("specimen"))

    await gemini.extractor().extract(plain(300, 200))

    config = gemini.payload["generationConfig"]
    assert config["temperature"] == 0
    assert config["maxOutputTokens"] == 256
    assert config["thinkingConfig"] == {"thinking_level": "MINIMAL"}
    assert config["responseMimeType"] == "application/json"
    schema = config["responseJsonSchema"]
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == set(schema["properties"])
    constraints = {
        name: field.get("anyOf", [field])[0] for name, field in schema["properties"].items()
    }
    assert constraints["dni_number"]["pattern"] == "^[0-9]{8}$"
    assert constraints["check_digit"]["pattern"] == "^[0-9]$"
    assert constraints["surnames"]["maxLength"] == constraints["given_names"]["maxLength"] == 74
    assert constraints["birth_date"]["format"] == constraints["expiry_date"]["format"] == "date"


async def test_rejects_an_image_that_cannot_be_decoded_without_calling_the_model() -> None:
    gemini = FakeGemini(recorded("specimen"))

    with pytest.raises(UnsupportedImageError):
        await gemini.extractor().extract(b"not an image")

    assert gemini.requests == []


# --- Answers: recorded from the real API, some with one field changed. ---

IMAGE = plain(300, 200)


async def test_reads_every_field_of_the_document() -> None:
    document = await FakeGemini(recorded("specimen")).extractor().extract(IMAGE)

    assert document == ExtractedDocument(
        full_name="MARIA MONICA MILAGROS RIVADENEIRA BENAVENTE DE RUIZ",
        dni="41326541",
        check_digit="5",
        birth_date=date(1987, 9, 28),
        expiry_date=date(2027, 1, 1),
    )


async def test_optional_fields_can_be_missing() -> None:
    body = recorded_with(
        surnames=None, given_names=None, check_digit=None, birth_date=None, expiry_date=None
    )

    document = await FakeGemini(body).extractor().extract(IMAGE)

    assert document == ExtractedDocument(full_name="", dni="41326541")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"given_names": None, "surnames": "QUISPE ROJAS"}, "QUISPE ROJAS"),
        ({"given_names": "ANA", "surnames": None}, "ANA"),
        ({"given_names": " ANA \n LUZ ", "surnames": "  QUISPE"}, "ANA LUZ QUISPE"),
    ],
)
async def test_joins_the_name_with_single_spaces(changes: dict[str, Any], expected: str) -> None:
    document = await FakeGemini(recorded_with(**changes)).extractor().extract(IMAGE)

    assert document.full_name == expected


async def test_the_longest_name_fits_in_the_database_column() -> None:
    body = recorded_with(given_names="A" * 74, surnames="B" * 74)

    document = await FakeGemini(body).extractor().extract(IMAGE)

    assert len(document.full_name) == 149


async def test_reports_an_image_that_is_not_a_document() -> None:
    with pytest.raises(DocumentNotRecognizedError):
        await FakeGemini(recorded("not-a-document")).extractor().extract(IMAGE)


async def test_ignores_the_fields_when_the_image_is_not_a_document() -> None:
    with pytest.raises(DocumentNotRecognizedError):
        await FakeGemini(recorded_with(is_identity_document=False)).extractor().extract(IMAGE)


async def test_reports_an_unreadable_document_number() -> None:
    with pytest.raises(UnreadableDocumentNumberError):
        await FakeGemini(recorded("unreadable")).extractor().extract(IMAGE)


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"dni_number": "1234567"}, id="7-digit-number"),
        pytest.param({"dni_number": "123456789"}, id="9-digit-number"),
        pytest.param({"dni_number": "١٢٣٤٥٦٧٨"}, id="number-in-another-alphabet"),
        pytest.param({"dni_number": 41326541}, id="number-not-as-text"),
        pytest.param({"check_digit": "K"}, id="check-digit-is-a-letter"),
        pytest.param({"check_digit": "55"}, id="two-check-digits"),
        pytest.param({"check_digit": "\u0665"}, id="check-digit-in-another-alphabet"),
        pytest.param({"birth_date": "28/09/1987"}, id="date-not-iso"),
        pytest.param({"expiry_date": "2027-02-30"}, id="impossible-date"),
        pytest.param({"surnames": "A" * 75}, id="surnames-too-long"),
        pytest.param({"given_names": "A" * 75}, id="given-names-too-long"),
        pytest.param({"is_identity_document": "true"}, id="boolean-as-text"),
        pytest.param({"status": "VERIFIED"}, id="unknown-field"),
    ],
)
async def test_an_answer_outside_the_schema_is_unavailable(changes: dict[str, Any]) -> None:
    with pytest.raises(ExtractionUnavailableError, match="does not match the schema"):
        await FakeGemini(recorded_with(**changes)).extractor().extract(IMAGE)


async def test_an_answer_with_a_missing_field_is_unavailable() -> None:
    body = recorded("specimen")
    body["candidates"][0]["content"]["parts"][0]["text"] = '{"is_identity_document": true}'

    with pytest.raises(ExtractionUnavailableError, match="does not match the schema"):
        await FakeGemini(body).extractor().extract(IMAGE)


async def test_a_truncated_answer_is_unavailable() -> None:
    with pytest.raises(ExtractionUnavailableError, match="MAX_TOKENS"):
        await FakeGemini(recorded("truncated")).extractor().extract(IMAGE)


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "SAFETY"])
async def test_an_unfinished_answer_is_unavailable_even_if_it_matches_the_schema(
    reason: str,
) -> None:
    body = recorded("specimen")
    body["candidates"][0]["finishReason"] = reason

    with pytest.raises(ExtractionUnavailableError, match=reason):
        await FakeGemini(body).extractor().extract(IMAGE)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"promptFeedback": {"blockReason": "SAFETY"}}, id="blocked"),
        pytest.param({"candidates": []}, id="no-candidates"),
        pytest.param({"candidates": [{"finishReason": "STOP"}]}, id="no-content"),
    ],
)
async def test_an_empty_answer_is_unavailable(body: dict[str, Any]) -> None:
    with pytest.raises(ExtractionUnavailableError):
        await FakeGemini(body).extractor().extract(IMAGE)


async def test_an_invalid_answer_does_not_leak_personal_data_into_the_traceback() -> None:
    """The error will be logged, and the rejected answer holds the name and the number."""
    body = recorded_with(dni_number="41326541-5", surnames="RIVADENEIRA" * 10)

    with pytest.raises(ExtractionUnavailableError) as caught:
        await FakeGemini(body).extractor().extract(IMAGE)

    logged = "".join(traceback.format_exception(caught.value))
    assert "41326541" not in logged
    assert "RIVADENEIRA" not in logged


# --- Service failures. ---


async def test_an_unknown_model_is_unavailable_and_says_why() -> None:
    gemini = FakeGemini(recorded("unknown-model"), status=404)

    with pytest.raises(ExtractionUnavailableError, match="404 NOT_FOUND"):
        await gemini.extractor().extract(IMAGE)


@pytest.mark.parametrize("status", [429, 500, 503])
async def test_an_api_error_is_unavailable_and_is_not_retried(status: int) -> None:
    """A retry would spend the quota shared by the whole application (15 per minute)."""
    gemini = FakeGemini({"error": {"code": status, "message": "x", "status": "X"}}, status)

    with pytest.raises(ExtractionUnavailableError, match=str(status)):
        await gemini.extractor().extract(IMAGE)

    assert len(gemini.requests) == 1


@pytest.mark.parametrize("error", [httpx2.ConnectError, httpx2.ReadTimeout, httpx2.ReadError])
async def test_a_network_failure_is_unavailable(error: type[httpx2.TransportError]) -> None:
    async def fail(request: httpx2.Request) -> httpx2.Response:
        raise error("failed", request=request)

    with pytest.raises(ExtractionUnavailableError, match=error.__name__):
        await FakeGemini(answer=fail).extractor().extract(IMAGE)


async def test_a_success_that_is_not_json_is_unavailable() -> None:
    async def html(_: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, text="<html>proxy error</html>")

    with pytest.raises(ExtractionUnavailableError):
        await FakeGemini(answer=html).extractor().extract(IMAGE)


async def test_a_success_with_another_structure_does_not_leak_its_content() -> None:
    body = recorded("specimen")
    body["candidates"][0]["content"]["parts"][0]["text"] = {"surnames": "RIVADENEIRA"}

    with pytest.raises(ExtractionUnavailableError, match="unexpected response") as caught:
        await FakeGemini(body).extractor().extract(IMAGE)

    logged = "".join(traceback.format_exception(caught.value))
    assert "RIVADENEIRA" not in logged


async def test_a_slow_answer_is_unavailable() -> None:
    """The limit covers the whole call: the HTTP timeout only covers each network operation."""

    async def wait(_: httpx2.Request) -> httpx2.Response:
        await asyncio.sleep(30)
        return httpx2.Response(200, json=recorded("specimen"))

    async with asyncio.timeout(5):
        with pytest.raises(ExtractionUnavailableError, match="did not answer"):
            await FakeGemini(answer=wait).extractor(timeout_seconds=0.05).extract(IMAGE)


async def test_closing_the_extractor_closes_its_connections() -> None:
    gemini = FakeGemini(recorded("specimen"))
    extractor = gemini.extractor()
    await extractor.extract(SPECIMEN.read_bytes())

    await extractor.close()

    # httpx2 refuses to use a closed client.
    with pytest.raises(RuntimeError, match="closed"):
        await extractor.extract(SPECIMEN.read_bytes())
    assert len(gemini.requests) == 1
