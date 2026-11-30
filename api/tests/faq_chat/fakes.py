"""In-memory versions of the assistant's ports."""

import asyncio
from collections.abc import Sequence

from app.faq_chat.adapters.providers import AssistantAdapters
from app.faq_chat.models import FaqEntry, GeneratedAnswer


class FakeEmbedder:
    """Without `entry_vectors`, every entry matches the default question exactly."""

    def __init__(
        self,
        question_vector: list[float] | None = None,
        entry_vectors: list[list[float]] | None = None,
    ) -> None:
        self.question_vector = question_vector or [1.0, 0.0]
        self.entry_vectors = entry_vectors
        self.error: Exception | None = None
        self.entries_delay: float = 0
        self.question_delay: float = 0
        self.entry_calls = 0
        self.questions: list[str] = []

    async def embed_entries(self, entries: Sequence[FaqEntry]) -> list[list[float]]:
        self.entry_calls += 1
        await asyncio.sleep(self.entries_delay)
        if self.error is not None:
            raise self.error
        return self.entry_vectors or [[1.0, 0.0] for _ in entries]

    async def embed_question(self, question: str) -> list[float]:
        self.questions.append(question)
        await asyncio.sleep(self.question_delay)
        return self.question_vector


class FakeGenerator:
    """Without `result`, answers citing the first entry."""

    def __init__(self, result: GeneratedAnswer | Exception | None = None) -> None:
        self.result = result
        self.delay: float = 0
        self.calls: list[tuple[str, list[FaqEntry]]] = []

    async def generate(self, question: str, entries: Sequence[FaqEntry]) -> GeneratedAnswer:
        self.calls.append((question, list(entries)))
        await asyncio.sleep(self.delay)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result or GeneratedAnswer(True, "Respuesta.", (entries[0].id,))


class FakeAssistant:
    """The adapters that `create_app` receives. `closed` tells whether they were closed."""

    def __init__(
        self, embedder: FakeEmbedder | None = None, generator: FakeGenerator | None = None
    ) -> None:
        self.embedder = embedder or FakeEmbedder()
        self.generator = generator or FakeGenerator()
        self.closed = False

    async def _close(self) -> None:
        self.closed = True

    def adapters(self) -> AssistantAdapters:
        return AssistantAdapters(self.embedder, self.generator, self._close)
