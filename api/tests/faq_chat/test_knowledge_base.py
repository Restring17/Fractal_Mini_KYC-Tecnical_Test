import json
from pathlib import Path
from typing import Any

import pytest

from app.faq_chat.knowledge_base import load_entries
from app.faq_chat.models import FaqEntry

ENTRY = {"id": "photo-format", "topic": "photo", "question": "¿Formato?", "answer": "JPG o PNG."}


def _write(path: Path, content: Any) -> Path:
    file = path / "faq.json"
    file.write_text(json.dumps(content), encoding="utf-8")
    return file


def test_loads_the_entries_in_order(tmp_path: Path) -> None:
    other = ENTRY | {"id": "photo-size"}

    entries = load_entries(_write(tmp_path, [ENTRY, other]))

    assert entries == (
        FaqEntry("photo-format", "photo", "¿Formato?", "JPG o PNG."),
        FaqEntry("photo-size", "photo", "¿Formato?", "JPG o PNG."),
    )


def test_the_real_knowledge_base_is_valid() -> None:
    assert len(load_entries()) >= 20


@pytest.mark.parametrize(
    "content",
    [
        pytest.param([], id="empty"),
        pytest.param([ENTRY, ENTRY], id="repeated-id"),
        pytest.param([ENTRY | {"answer": " "}], id="blank-field"),
        pytest.param([ENTRY | {"id": ""}], id="empty-id"),
        pytest.param([ENTRY | {"extra": "x"}], id="unknown-field"),
        pytest.param([{"id": "photo-format"}], id="missing-fields"),
        pytest.param({"entries": [ENTRY]}, id="not-a-list"),
    ],
)
def test_an_invalid_knowledge_base_fails(tmp_path: Path, content: Any) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        load_entries(_write(tmp_path, content))


def test_a_file_that_is_not_json_fails(tmp_path: Path) -> None:
    file = tmp_path / "faq.json"
    file.write_text("[", encoding="utf-8")

    with pytest.raises(ValueError, match="JSON"):
        load_entries(file)
