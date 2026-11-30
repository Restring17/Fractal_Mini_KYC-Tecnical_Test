import pytest
from google import genai
from pydantic import SecretStr

from app.faq_chat.adapters import providers
from app.faq_chat.adapters.gemini_embedder import GeminiEmbedder
from app.faq_chat.adapters.gemini_generator import GeminiAnswerGenerator
from app.faq_chat.errors import AssistantUnavailableError
from app.shared.config import Settings
from tests.faq_chat.adapters.gemini import FakeGemini, embeddings
from tests.faq_chat.builders import A


async def test_both_adapters_share_one_client_that_can_be_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gemini = FakeGemini(embeddings([1.0]))
    keys: list[str] = []

    def create_client(api_key: SecretStr) -> genai.Client:
        keys.append(api_key.get_secret_value())
        return gemini.client()

    monkeypatch.setattr(providers, "create_client", create_client)
    adapters = providers.create_assistant_adapters(
        Settings(
            gemini_api_key=SecretStr("test-key"),
            gemini_model="chat-model",
            gemini_embedding_model="embedding-model",
        )
    )
    assert isinstance(adapters.embedder, GeminiEmbedder)
    assert isinstance(adapters.generator, GeminiAnswerGenerator)
    assert keys == ["test-key"]

    await adapters.embedder.embed_question("¿Hola?")
    # The body is not an answer, but the request shows the model.
    with pytest.raises(AssistantUnavailableError):
        await adapters.generator.generate("¿Hola?", [A])
    paths = [request.url.path for request in gemini.requests]
    assert "/embedding-model:" in paths[0]
    assert "/chat-model:" in paths[1]
    await adapters.close()

    # httpx2 refuses to use a closed client.
    with pytest.raises(RuntimeError, match="closed"):
        await adapters.embedder.embed_question("¿Hola?")
    with pytest.raises(RuntimeError, match="closed"):
        await adapters.generator.generate("¿Hola?", [A])


def test_the_assistant_needs_an_api_key() -> None:
    with pytest.raises(ValueError, match="GEMINI_API_KEY is required"):
        providers.create_assistant_adapters(Settings(gemini_api_key=SecretStr("")))
