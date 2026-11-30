"""FAQ entries shared by the tests."""

from app.faq_chat.models import FaqEntry


def entry(entry_id: str) -> FaqEntry:
    return FaqEntry(entry_id, "topic", f"Question {entry_id}", f"Answer {entry_id}")


A, B, C, D = (entry(name) for name in "abcd")
ENTRIES = (A, B, C, D)
