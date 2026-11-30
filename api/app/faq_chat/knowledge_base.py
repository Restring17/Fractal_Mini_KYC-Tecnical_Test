"""Loads the FAQ entries, which are part of the code (RF-FAQ-02)."""

from pathlib import Path
from typing import Annotated

from pydantic import ConfigDict, StringConstraints, TypeAdapter
from pydantic.dataclasses import dataclass

from app.faq_chat.models import FaqEntry

_PATH = Path(__file__).parent / "data" / "faq.es.json"

_Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


@dataclass(config=ConfigDict(extra="forbid", strict=True))
class _Entry:
    id: _Text
    topic: _Text
    question: _Text
    answer: _Text


_ENTRIES = TypeAdapter(list[_Entry])


def load_entries(path: Path = _PATH) -> tuple[FaqEntry, ...]:
    """Load and validate the entries. An invalid file is a bug, so the API must not start."""
    entries = _ENTRIES.validate_json(path.read_bytes())
    if not entries:
        raise ValueError("The FAQ knowledge base is empty")
    if len({entry.id for entry in entries}) != len(entries):
        raise ValueError("The FAQ knowledge base repeats an id")
    return tuple(FaqEntry(e.id, e.topic, e.question, e.answer) for e in entries)
