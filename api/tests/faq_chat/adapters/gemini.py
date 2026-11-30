"""The real Gemini SDK on a fake HTTP transport: no network, real requests and parsing."""

import json
from typing import Any

import httpx2
from google import genai
from google.genai import types


def embeddings(*vectors: list[float]) -> dict[str, Any]:
    return {"embeddings": [{"values": vector} for vector in vectors]}


def generated(text: str, reason: str = "STOP") -> dict[str, Any]:
    content = {"role": "model", "parts": [{"text": text}]}
    return {"candidates": [{"content": content, "finishReason": reason}]}


class FakeGemini:
    """Answers every request in the same way and keeps the requests."""

    def __init__(self, body: object, status: int = 200, error: Exception | None = None) -> None:
        self.requests: list[httpx2.Request] = []
        self._body = body
        self._status = status
        self._error = error

    async def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        return httpx2.Response(self._status, json=self._body)

    def client(self) -> genai.Client:
        options = types.HttpOptions(
            async_client_args={"transport": httpx2.MockTransport(self._handle)}
        )
        return genai.Client(api_key="test-key", http_options=options)

    @property
    def payload(self) -> dict[str, Any]:
        """The JSON body of the only request."""
        [request] = self.requests
        return json.loads(request.content)
