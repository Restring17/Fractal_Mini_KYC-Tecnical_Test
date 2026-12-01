"""Use case of the FAQ assistant (UC-03)."""

import asyncio
import logging
import time
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.models import FaqAnswer, FaqEntry
from app.faq_chat.ports import AnswerGenerator, Embedder
from app.faq_chat.retrieval import FaqIndex, Match

_logger = logging.getLogger(__name__)

# Questions that ask several things at once can leave the right entry out of the top 3 (T-26).
_TOP_K = 8

# Fixed, so the model never words it (RF-FAQ-06).
NO_INFORMATION = FaqAnswer(
    answered=False,
    answer="No tengo esa información. Para resolver tu duda, contacta con el banco.",
    sources=(),
)


@dataclass(frozen=True, slots=True)
class AssistantLimits:
    min_similarity: float
    # For a whole question (RF-FAQ-09), and for the attempt at startup.
    timeout_seconds: float = 15
    # Between the start of two attempts to compute the embeddings of the entries.
    retry_seconds: float = 30


class AskQuestion:
    """Retrieve the most similar entries and answer only with them.

    The embeddings of the entries are computed at startup. If that fails, the API still starts
    and a later question tries again, so the assistant never stops the verifications.
    """

    def __init__(
        self,
        entries: Sequence[FaqEntry],
        embedder: Embedder,
        generator: AnswerGenerator,
        limits: AssistantLimits,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._entries = entries
        self._embedder = embedder
        self._generator = generator
        self._limits = limits
        self._clock = clock
        self._index: FaqIndex | None = None
        self._lock = asyncio.Lock()
        self._next_attempt_at = float("-inf")

    async def prepare(self) -> None:
        """Compute the index at startup. A failure of the AI service is only logged."""
        try:
            async with self._time_limit():
                await self._get_index()
        except AssistantUnavailableError as error:
            _logger.warning("FAQ assistant not ready: %s", error)

    async def __call__(self, question: str) -> FaqAnswer:
        """Answer a question. Raise `AssistantUnavailableError` if it cannot (RF-FAQ-09)."""
        async with self._time_limit():
            matches = await self._retrieve(question)
            if matches[0].similarity < self._limits.min_similarity:
                return NO_INFORMATION
            return await self._generate(question, [match.entry for match in matches])

    @asynccontextmanager
    async def _time_limit(self) -> AsyncGenerator[None]:
        """Limit all the calls together, including the wait for an attempt in progress."""
        try:
            async with asyncio.timeout(self._limits.timeout_seconds):
                yield
        except TimeoutError:
            raise AssistantUnavailableError(
                f"The assistant did not finish within {self._limits.timeout_seconds} s"
            ) from None

    async def _retrieve(self, question: str) -> list[Match]:
        index = await self._get_index()
        vector = await self._embedder.embed_question(question)
        try:
            return index.search(vector, _TOP_K)
        except ValueError as error:
            raise AssistantUnavailableError(str(error)) from None

    async def _generate(self, question: str, entries: Sequence[FaqEntry]) -> FaqAnswer:
        generated = await self._generator.generate(question, entries)
        retrieved = {entry.id: entry for entry in entries}
        # `dict.fromkeys` removes the repeated ids and keeps the order.
        sources = tuple(
            retrieved[source]
            for source in dict.fromkeys(generated.source_ids)
            if source in retrieved
        )
        if not generated.answered or not sources:
            return NO_INFORMATION
        return FaqAnswer(answered=True, answer=generated.answer, sources=sources)

    async def _get_index(self) -> FaqIndex:
        """Return the index, computing it if needed. Simultaneous questions share one attempt."""
        async with self._lock:
            if self._index is None:
                now = self._clock()
                if now < self._next_attempt_at:
                    raise AssistantUnavailableError(
                        "Waiting before computing the FAQ embeddings again"
                    )
                # Set before the call, so it also counts if the time limit cancels the attempt.
                # Each attempt embeds every entry, which could use up the quota.
                self._next_attempt_at = now + self._limits.retry_seconds
                vectors = await self._embedder.embed_entries(self._entries)
                try:
                    self._index = FaqIndex(self._entries, vectors)
                except ValueError as error:
                    raise AssistantUnavailableError(str(error)) from None
            return self._index
