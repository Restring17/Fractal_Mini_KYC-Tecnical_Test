"""Exact search by cosine similarity, in memory (ADR-09)."""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from app.faq_chat.models import FaqEntry


@dataclass(frozen=True, slots=True)
class Match:
    entry: FaqEntry
    similarity: float


class FaqIndex:
    """One normalised row per entry, so a matrix-vector product gives the cosines."""

    def __init__(self, entries: Sequence[FaqEntry], vectors: Sequence[Sequence[float]]) -> None:
        """Raise `ValueError` unless there is one valid embedding per entry."""
        if len(vectors) != len(entries):
            raise ValueError(f"Expected {len(entries)} embeddings, got {len(vectors)}")
        if len({len(vector) for vector in vectors}) != 1:
            raise ValueError("The embeddings do not have the same size")
        self._entries = tuple(entries)
        self._matrix = _normalise(vectors)

    def search(self, vector: Sequence[float], k: int) -> list[Match]:
        """Return the `k` most similar entries, best first.

        Raise `ValueError` if the embedding is not valid or does not match the index.
        """
        if len(vector) != self._matrix.shape[1]:
            raise ValueError("The question embedding and the index do not have the same size")
        similarities = self._matrix @ _normalise([vector])[0]
        best: list[int] = np.argsort(-similarities, kind="stable")[:k].tolist()
        return [Match(self._entries[i], float(similarities[i])) for i in best]


def _normalise(vectors: Sequence[Sequence[float]]) -> NDArray[np.float64]:
    matrix = np.asarray(vectors, dtype=np.float64)
    lengths = np.linalg.norm(matrix, axis=1, keepdims=True)
    # The length is also infinite or NaN when any of the values is.
    if not np.all(np.isfinite(lengths) & (lengths > 0)):
        raise ValueError("An embedding is empty, zero or not finite")
    return matrix / lengths
