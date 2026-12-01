"""The real Gemini SDK on a fake HTTP transport: no network, real requests and parsing."""

import base64
import json
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx2
from google import genai
from google.genai import types
from PIL import Image

from app.onboarding.adapters.gemini_extractor import GeminiDocumentExtractor

RECORDINGS = Path(__file__).parent / "recordings"

type Answer = Callable[[httpx2.Request], Awaitable[httpx2.Response]]


def recorded(name: str) -> dict[str, Any]:
    """A response body recorded from the Gemini API (T-17)."""
    return json.loads((RECORDINGS / f"{name}.json").read_text())


def recorded_with(**changes: object) -> dict[str, Any]:
    """The recorded reading of the specimen with some fields changed."""
    body = recorded("specimen")
    part = body["candidates"][0]["content"]["parts"][0]
    part["text"] = json.dumps(json.loads(part["text"]) | changes)
    return body


class FakeGemini:
    """Answers every request in the same way and keeps the requests."""

    def __init__(
        self, body: object = None, status: int = 200, answer: Answer | None = None
    ) -> None:
        self.requests: list[httpx2.Request] = []
        self._body = body
        self._status = status
        self._answer = answer

    async def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self._answer is not None:
            return await self._answer(request)
        return httpx2.Response(self._status, json=self._body)

    def extractor(self, timeout_seconds: float = 15) -> GeminiDocumentExtractor:
        options = types.HttpOptions(
            async_client_args={"transport": httpx2.MockTransport(self._handle)}
        )
        client = genai.Client(api_key="test-key", http_options=options)
        return GeminiDocumentExtractor(client, "test-model", timeout_seconds)

    @property
    def payload(self) -> dict[str, Any]:
        """The JSON body of the only request."""
        [request] = self.requests
        return json.loads(request.content)

    @property
    def sent_bytes(self) -> bytes:
        """The only part of the user turn: the image."""
        [turn] = self.payload["contents"]
        [part] = turn["parts"]
        assert part["inlineData"]["mime_type"] == "image/jpeg"
        data: str = part["inlineData"]["data"]
        return base64.b64decode(data.replace("-", "+").replace("_", "/"))

    @property
    def sent_image(self) -> Image.Image:
        return Image.open(BytesIO(self.sent_bytes))
