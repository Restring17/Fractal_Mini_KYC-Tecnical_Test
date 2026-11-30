import traceback
from typing import Any

import httpx2
import pytest

from app.faq_chat.adapters.gemini_embedder import GeminiEmbedder
from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.knowledge_base import load_entries
from tests.faq_chat.adapters.gemini import FakeGemini, embeddings
from tests.faq_chat.builders import A, B

QUESTION = "Mi DNI es 41326541"


def _embedder(gemini: FakeGemini) -> GeminiEmbedder:
    return GeminiEmbedder(gemini.client(), "test-model")


def _text(request: dict[str, Any]) -> str:
    [part] = request["content"]["parts"]
    return part["text"]


async def test_embeds_all_the_entries_with_one_request() -> None:
    entries = load_entries()
    vectors = [[float(i), 1.0] for i in range(len(entries))]
    gemini = FakeGemini(embeddings(*vectors))

    assert await _embedder(gemini).embed_entries(entries) == vectors

    requests = gemini.payload["requests"]
    assert [_text(request) for request in requests] == [
        f"{e.question}\n{e.answer}" for e in entries
    ]
    assert {request["taskType"] for request in requests} == {"RETRIEVAL_DOCUMENT"}
    assert not any("title" in request or "outputDimensionality" in request for request in requests)
    assert gemini.requests[0].url.path.endswith("/models/test-model:batchEmbedContents")


async def test_embeds_a_question_as_a_question() -> None:
    gemini = FakeGemini(embeddings([0.5, 0.25]))

    assert await _embedder(gemini).embed_question(QUESTION) == [0.5, 0.25]

    [request] = gemini.payload["requests"]
    assert _text(request) == QUESTION
    assert request["taskType"] == "QUESTION_ANSWERING"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(embeddings([1.0]), id="one-for-two-texts"),
        pytest.param(embeddings([1.0], [1.0], [1.0]), id="too-many"),
        pytest.param({}, id="none"),
        pytest.param({"embeddings": [{"values": [1.0]}, {}]}, id="one-without-values"),
    ],
)
async def test_there_must_be_one_embedding_per_text(body: dict[str, Any]) -> None:
    """`gemini-embedding-2` returns a single embedding for a list of texts."""
    with pytest.raises(AssistantUnavailableError, match="embedding"):
        await _embedder(FakeGemini(body)).embed_entries([A, B])


async def test_an_api_error_is_unavailable_and_is_not_retried() -> None:
    error = {"error": {"code": 429, "message": QUESTION, "status": "RESOURCE_EXHAUSTED"}}
    gemini = FakeGemini(error, status=429)

    with pytest.raises(AssistantUnavailableError, match="429 RESOURCE_EXHAUSTED") as caught:
        await _embedder(gemini).embed_question(QUESTION)

    assert len(gemini.requests) == 1
    assert "41326541" not in "".join(traceback.format_exception(caught.value))


async def test_a_network_failure_is_unavailable() -> None:
    gemini = FakeGemini(None, error=httpx2.ConnectError("failed"))

    with pytest.raises(AssistantUnavailableError, match="ConnectError"):
        await _embedder(gemini).embed_question(QUESTION)
