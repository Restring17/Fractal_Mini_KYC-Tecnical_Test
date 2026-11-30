"""Data of the FAQ assistant. It never holds customer or attempt data (RF-FAQ-10)."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FaqEntry:
    id: str
    topic: str
    question: str
    answer: str


@dataclass(frozen=True, slots=True)
class GeneratedAnswer:
    """What the model returned. `source_ids` has not been checked."""

    answered: bool
    answer: str
    source_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FaqAnswer:
    """What the customer gets."""

    answered: bool
    answer: str
    sources: tuple[FaqEntry, ...]
