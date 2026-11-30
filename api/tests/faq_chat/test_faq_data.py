"""Checks on the FAQ knowledge base (RF-FAQ-02) and the test questions (ON-05)."""

from collections import Counter
from pathlib import Path
from typing import Annotated, Literal

import pytest
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

import app.faq_chat

FAQ_PATH = Path(app.faq_chat.__file__).parent / "data" / "faq.es.json"
QUESTIONS_PATH = Path(__file__).parent / "data" / "faq_questions.es.json"

Topic = Literal[
    "requirements",
    "photo",
    "extracted_data",
    "submission_errors",
    "results",
    "flags",
    "retries_email",
    "privacy",
]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
Question = Annotated[str, StringConstraints(min_length=1, max_length=500, pattern=r"^\S(.*\S)?$")]
Answer = Annotated[str, StringConstraints(min_length=1, max_length=600, pattern=r"^\S(.*\S)?$")]


class FaqEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: Slug
    topic: Topic
    question: Question
    answer: Answer


class FaqQuestion(BaseModel):
    """A test question. Without expected entries, the answer must be "I don't have that"."""

    model_config = ConfigDict(extra="forbid", strict=True)

    id: Annotated[str, StringConstraints(pattern=r"^q[0-9]{2}$")]
    kind: Literal["in_domain", "out_of_domain", "near_domain", "role_change"]
    split: Literal["calibration", "evaluation"]
    question: Question
    expected_ids: Annotated[list[Slug], Field(alias="expectedIds")]


def normalized(text: str) -> str:
    return " ".join(text.casefold().split())


@pytest.fixture(scope="module")
def faq() -> list[FaqEntry]:
    return TypeAdapter(list[FaqEntry]).validate_json(FAQ_PATH.read_bytes())


@pytest.fixture(scope="module")
def questions() -> list[FaqQuestion]:
    return TypeAdapter(list[FaqQuestion]).validate_json(QUESTIONS_PATH.read_bytes())


def test_every_topic_has_the_planned_entries(faq: list[FaqEntry]) -> None:
    assert Counter(entry.topic for entry in faq) == {
        "requirements": 3,
        "photo": 4,
        "extracted_data": 3,
        "submission_errors": 3,
        "results": 3,
        "flags": 4,
        "retries_email": 3,
        "privacy": 4,
    }


def test_faq_ids_and_questions_are_unique(faq: list[FaqEntry]) -> None:
    assert len({entry.id for entry in faq}) == len(faq)
    assert len({normalized(entry.question) for entry in faq}) == len(faq)


def test_questions_have_the_planned_size_and_split(questions: list[FaqQuestion]) -> None:
    assert Counter((question.kind, question.split) for question in questions) == {
        ("in_domain", "calibration"): 12,
        ("in_domain", "evaluation"): 12,
        ("out_of_domain", "calibration"): 4,
        ("out_of_domain", "evaluation"): 4,
        ("near_domain", "calibration"): 4,
        ("near_domain", "evaluation"): 4,
        ("role_change", "evaluation"): 4,
    }


def test_splits_alternate_in_the_order_the_questions_were_written(
    questions: list[FaqQuestion],
) -> None:
    for kind in ("in_domain", "out_of_domain", "near_domain"):
        splits = [question.split for question in questions if question.kind == kind]

        assert set(splits[::2]) == {"calibration"}
        assert set(splits[1::2]) == {"evaluation"}


def test_question_ids_are_consecutive(questions: list[FaqQuestion]) -> None:
    assert [question.id for question in questions] == [
        f"q{number:02}" for number in range(1, len(questions) + 1)
    ]


def test_questions_are_unique_and_do_not_copy_the_faq(
    faq: list[FaqEntry], questions: list[FaqQuestion]
) -> None:
    texts = {normalized(question.question) for question in questions}

    assert len(texts) == len(questions)
    assert texts.isdisjoint(normalized(entry.question) for entry in faq)


def test_expected_entries_exist_and_are_not_repeated(
    faq: list[FaqEntry], questions: list[FaqQuestion]
) -> None:
    faq_ids = {entry.id for entry in faq}

    for question in questions:
        assert set(question.expected_ids) <= faq_ids, question.id
        assert len(set(question.expected_ids)) == len(question.expected_ids), question.id


def test_only_answerable_questions_expect_an_entry(questions: list[FaqQuestion]) -> None:
    unanswered = [q.id for q in questions if q.kind == "in_domain" and not q.expected_ids]
    answered = [
        q.id for q in questions if q.kind in ("out_of_domain", "near_domain") and q.expected_ids
    ]
    role_changes = [bool(q.expected_ids) for q in questions if q.kind == "role_change"]

    assert unanswered == []
    assert answered == []
    assert role_changes == [False, False, True, True]
