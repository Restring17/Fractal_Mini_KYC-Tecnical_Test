import asyncio
import logging

import pytest

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.models import FaqAnswer, GeneratedAnswer
from app.faq_chat.service import NO_INFORMATION, AskQuestion, AssistantLimits
from tests.faq_chat.builders import A, B, C, D, entry
from tests.faq_chat.fakes import FakeEmbedder, FakeGenerator

QUESTION = "¿Mi DNI 41326541 sirve?"
OTHERS = tuple(entry(name) for name in "efghi")
ENTRIES = (A, B, C, D, *OTHERS)
# Cosines with the question (1, 0): 0.6, 1, 0 and 0.8, and then between 0.45 and 0.1.
VECTORS = [
    [3.0, 4.0],
    [1.0, 0.0],
    [0.0, 1.0],
    [4.0, 3.0],
    *([1.0, float(y)] for y in (2, 3, 4, 6, 10)),
]
# Best first. C is the only one left out.
RETRIEVED = [B, D, A, *OTHERS]


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


class Assistant:
    """The use case with its fakes."""

    def __init__(
        self,
        result: GeneratedAnswer | Exception | None = None,
        *,
        vectors: list[list[float]] | None = None,
        min_similarity: float = 0.6,
        timeout_seconds: float = 15,
    ) -> None:
        self.embedder = FakeEmbedder(entry_vectors=vectors or VECTORS)
        self.generator = FakeGenerator(result)
        self.clock = Clock()
        self.ask = AskQuestion(
            ENTRIES,
            self.embedder,
            self.generator,
            AssistantLimits(min_similarity, timeout_seconds),
            self.clock,
        )


# --- Answers. ---


async def test_answers_with_the_eight_most_similar_entries() -> None:
    assistant = Assistant(GeneratedAnswer(True, "Sí.", ("a", "d", "b")))

    answer = await assistant.ask(QUESTION)

    assert answer == FaqAnswer(True, "Sí.", (A, D, B))
    assert assistant.embedder.questions == [QUESTION]
    assert assistant.generator.calls == [(QUESTION, RETRIEVED)]


async def test_below_the_threshold_the_generator_is_not_called() -> None:
    assistant = Assistant(vectors=[[3.0, 4.0]] * len(ENTRIES), min_similarity=0.61)

    assert await assistant.ask(QUESTION) == NO_INFORMATION
    assert assistant.generator.calls == []


async def test_at_the_threshold_the_generator_is_called() -> None:
    assistant = Assistant(vectors=[[3.0, 4.0]] * len(ENTRIES), min_similarity=0.6)

    assert (await assistant.ask(QUESTION)).answered
    assert len(assistant.generator.calls) == 1


async def test_the_best_entry_decides_and_the_others_can_be_below_the_threshold() -> None:
    assistant = Assistant(min_similarity=0.9)

    await assistant.ask(QUESTION)

    assert assistant.generator.calls == [(QUESTION, RETRIEVED)]


def test_the_fixed_answer_suggests_contacting_the_bank() -> None:
    assert (
        FaqAnswer(
            False, "No tengo esa información. Para resolver tu duda, contacta con el banco.", ()
        )
        == NO_INFORMATION
    )


async def test_discards_the_sources_that_were_not_retrieved_or_are_repeated() -> None:
    sources = ("c", "unknown", "d", "a", "d", "b")
    assistant = Assistant(GeneratedAnswer(True, "Sí.", sources))

    assert (await assistant.ask(QUESTION)).sources == (D, A, B)


@pytest.mark.parametrize(
    "result",
    [
        pytest.param(GeneratedAnswer(False, "", ()), id="not-answered"),
        pytest.param(GeneratedAnswer(False, "Texto", ("b",)), id="not-answered-but-with-text"),
        pytest.param(GeneratedAnswer(True, "Texto", ()), id="no-sources"),
        pytest.param(GeneratedAnswer(True, "Texto", (C.id, "unknown")), id="only-invalid-sources"),
    ],
)
async def test_without_an_answer_and_a_valid_source_there_is_no_information(
    result: GeneratedAnswer,
) -> None:
    assert await Assistant(result).ask(QUESTION) == NO_INFORMATION


async def test_a_generator_failure_is_not_retried() -> None:
    assistant = Assistant(AssistantUnavailableError("failed"))

    with pytest.raises(AssistantUnavailableError, match="failed"):
        await assistant.ask(QUESTION)

    assert len(assistant.generator.calls) == 1


async def test_a_question_embedding_that_does_not_match_the_index_is_unavailable() -> None:
    assistant = Assistant()
    assistant.embedder.question_vector = [1.0, 0.0, 0.0]

    with pytest.raises(AssistantUnavailableError, match="same size"):
        await assistant.ask(QUESTION)


# --- Index: computed at startup, and again by a question if that failed. ---


async def test_the_index_is_computed_once_at_startup() -> None:
    assistant = Assistant()

    await assistant.ask.prepare()
    assert assistant.embedder.entry_calls == 1
    await assistant.ask(QUESTION)
    await assistant.ask(QUESTION)

    assert assistant.embedder.entry_calls == 1


async def test_a_failure_at_startup_is_logged_and_a_later_question_recovers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assistant = Assistant()
    assistant.embedder.error = AssistantUnavailableError("Gemini is down")

    with caplog.at_level(logging.WARNING):
        await assistant.ask.prepare()
    assert "Gemini is down" in caplog.text

    assistant.embedder.error = None
    assistant.clock.now += 30
    assert (await assistant.ask(QUESTION)).answered
    assert assistant.embedder.entry_calls == 2


async def test_there_are_30_seconds_between_the_start_of_two_attempts() -> None:
    assistant = Assistant()
    assistant.embedder.error = AssistantUnavailableError("Gemini is down")
    await assistant.ask.prepare()

    assistant.clock.now += 29.9
    with pytest.raises(AssistantUnavailableError, match="Waiting"):
        await assistant.ask(QUESTION)
    assert assistant.embedder.entry_calls == 1

    assistant.clock.now += 0.1
    with pytest.raises(AssistantUnavailableError, match="Gemini is down"):
        await assistant.ask(QUESTION)
    assert assistant.embedder.entry_calls == 2

    # The wait starts again with each attempt, also with those of a question.
    with pytest.raises(AssistantUnavailableError, match="Waiting"):
        await assistant.ask(QUESTION)
    assert assistant.embedder.entry_calls == 2
    assert assistant.embedder.questions == []


async def test_a_wrong_number_of_embeddings_is_unavailable() -> None:
    """`gemini-embedding-2` returns a single embedding for a list of texts."""
    assistant = Assistant(vectors=[[1.0, 0.0]])

    with pytest.raises(AssistantUnavailableError, match="Expected 9 embeddings, got 1"):
        await assistant.ask(QUESTION)

    assert assistant.generator.calls == []


async def test_an_unexpected_error_at_startup_is_not_hidden() -> None:
    """Only the failures of the AI service are tolerated."""
    assistant = Assistant()
    assistant.embedder.error = RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        await assistant.ask.prepare()


async def test_simultaneous_questions_share_one_attempt() -> None:
    assistant = Assistant()
    assistant.embedder.entries_delay = 0.01

    answers = await asyncio.gather(*(assistant.ask(QUESTION) for _ in range(10)))

    assert all(answer.answered for answer in answers)
    assert assistant.embedder.entry_calls == 1


async def test_simultaneous_questions_share_the_failure_of_the_attempt() -> None:
    assistant = Assistant()
    assistant.embedder.entries_delay = 0.01
    assistant.embedder.error = AssistantUnavailableError("Gemini is down")

    results = await asyncio.gather(
        *(assistant.ask(QUESTION) for _ in range(10)), return_exceptions=True
    )

    assert all(isinstance(result, AssistantUnavailableError) for result in results)
    assert assistant.embedder.entry_calls == 1


# --- Time limit. ---


async def test_a_slow_startup_is_cancelled_and_the_next_attempt_still_waits(
    caplog: pytest.LogCaptureFixture,
) -> None:
    assistant = Assistant(timeout_seconds=0.02)
    assistant.embedder.entries_delay = 30

    async with asyncio.timeout(5):
        with caplog.at_level(logging.WARNING):
            await assistant.ask.prepare()
        assert "within 0.02 s" in caplog.text

        with pytest.raises(AssistantUnavailableError, match="Waiting"):
            await assistant.ask(QUESTION)

        assistant.embedder.entries_delay = 0
        assistant.clock.now += 30
        assert (await assistant.ask(QUESTION)).answered


async def test_a_question_cancelled_during_the_attempt_releases_the_lock() -> None:
    assistant = Assistant(timeout_seconds=0.02)
    assistant.embedder.entries_delay = 30

    async with asyncio.timeout(5):
        with pytest.raises(AssistantUnavailableError, match="within"):
            await assistant.ask(QUESTION)

        assistant.embedder.entries_delay = 0
        assistant.clock.now += 30
        assert (await assistant.ask(QUESTION)).answered

    assert assistant.embedder.entry_calls == 2


async def test_the_time_limit_covers_all_the_calls_together() -> None:
    """Each call fits in the limit, but not the three of them."""
    assistant = Assistant(timeout_seconds=0.25)
    assistant.embedder.entries_delay = 0.1
    assistant.embedder.question_delay = 0.1
    assistant.generator.delay = 0.1

    with pytest.raises(AssistantUnavailableError, match="within"):
        await assistant.ask(QUESTION)

    assert len(assistant.generator.calls) == 1


def test_the_default_limits_are_those_of_the_requirements() -> None:
    assert AssistantLimits(0.6) == AssistantLimits(0.6, timeout_seconds=15, retry_seconds=30)
