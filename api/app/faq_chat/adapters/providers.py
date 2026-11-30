"""Creates the adapters of the assistant. The composition root calls it at startup."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.faq_chat.adapters.gemini_embedder import GeminiEmbedder
from app.faq_chat.adapters.gemini_generator import GeminiAnswerGenerator
from app.faq_chat.ports import AnswerGenerator, Embedder
from app.shared.config import Settings
from app.shared.gemini import create_client


@dataclass(frozen=True, slots=True)
class AssistantAdapters:
    embedder: Embedder
    generator: AnswerGenerator
    # Releases the connections of both when the application stops.
    close: Callable[[], Awaitable[None]]


def create_assistant_adapters(settings: Settings) -> AssistantAdapters:
    """Create the Gemini adapters, which share one client."""
    client = create_client(settings.gemini_api_key)
    return AssistantAdapters(
        embedder=GeminiEmbedder(client, settings.gemini_embedding_model),
        generator=GeminiAnswerGenerator(client, settings.gemini_model),
        close=client.aio.aclose,
    )
