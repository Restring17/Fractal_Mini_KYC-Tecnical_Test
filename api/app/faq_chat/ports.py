"""What the FAQ assistant needs from the AI service.

Every method raises `AssistantUnavailableError` if the service fails or gives an invalid answer.
The use case sets the time limit. Neither port receives customer or attempt data (RF-FAQ-10).
"""

from collections.abc import Sequence
from typing import Protocol

from app.faq_chat.models import FaqEntry, GeneratedAnswer


class Embedder(Protocol):
    async def embed_entries(self, entries: Sequence[FaqEntry]) -> list[list[float]]:
        """Return one embedding per entry, in the same order, with a single request."""
        ...

    async def embed_question(self, question: str) -> list[float]:
        """Return the embedding of a question, comparable with those of the entries."""
        ...


class AnswerGenerator(Protocol):
    async def generate(self, question: str, entries: Sequence[FaqEntry]) -> GeneratedAnswer:
        """Answer using only these entries."""
        ...
