import math

import pytest

from app.faq_chat.retrieval import FaqIndex
from tests.faq_chat.builders import ENTRIES, A, B, D, entry

NO_DIMENSIONS: list[list[float]] = [[], []]


def test_returns_the_most_similar_entries_first() -> None:
    # Cosines with (1, 0): 0.6, 1, 0 and 0.8. The lengths must not change the order.
    index = FaqIndex(ENTRIES, [[300, 400], [0.1, 0], [0, 50], [4, 3]])

    matches = index.search([7, 0], k=3)

    assert [match.entry for match in matches] == [B, D, A]
    assert [match.similarity for match in matches] == pytest.approx([1, 0.8, 0.6])


def test_similarity_can_be_negative() -> None:
    [match] = FaqIndex([A], [[-2, 0]]).search([1, 0], k=1)

    assert match.similarity == pytest.approx(-1)


def test_ties_keep_the_order_of_the_knowledge_base() -> None:
    # numpy's default sort already keeps the order of short lists.
    entries = [entry(str(number)) for number in range(100)]
    index = FaqIndex(entries, [[1, 0], [0, 1]] * 50)

    assert [match.entry for match in index.search([1, 0], k=50)] == entries[::2]


def test_returns_every_entry_when_there_are_fewer_than_k() -> None:
    assert len(FaqIndex([A, B], [[1, 0], [0, 1]]).search([1, 0], k=3)) == 2


@pytest.mark.parametrize(
    "vectors",
    [
        pytest.param([[1.0, 0.0]], id="one-vector-for-two-texts"),
        pytest.param([[1.0, 0.0]] * 3, id="too-many"),
        pytest.param([], id="none"),
        pytest.param([[1.0, 0.0], [1.0]], id="different-sizes"),
        pytest.param(NO_DIMENSIONS, id="no-dimensions"),
        pytest.param([[1.0, 0.0], [0.0, 0.0]], id="zero"),
        pytest.param([[1.0, 0.0], [math.nan, 1.0]], id="nan"),
        pytest.param([[1.0, 0.0], [math.inf, 1.0]], id="infinite"),
    ],
)
def test_rejects_invalid_entry_vectors(vectors: list[list[float]]) -> None:
    with pytest.raises(ValueError, match="embedding"):
        FaqIndex([A, B], vectors)


@pytest.mark.parametrize(
    "vector", [[], [1.0], [1.0, 0.0, 0.0], [0.0, 0.0], [math.nan, 1.0], [math.inf, 1.0]]
)
def test_rejects_an_invalid_question_vector(vector: list[float]) -> None:
    index = FaqIndex([A, B], [[1, 0], [0, 1]])

    with pytest.raises(ValueError, match="embedding"):
        index.search(vector, k=1)
