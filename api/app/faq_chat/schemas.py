"""Input and output of the FAQ assistant API (the OpenAPI contract)."""

from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

from app.faq_chat.models import FaqAnswer
from app.faq_chat.service import NO_INFORMATION

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


ANSWER_EXAMPLES: dict[str, JsonValue] = {
    "answered": {
        "summary": "Answered with its sources",
        "value": {
            "answered": True,
            "answer": "Debe ser una imagen JPG o PNG de 5 MB como máximo.",
            "sources": [
                {
                    "id": "photo-format-and-size",
                    "question": "¿Qué formato y tamaño debe tener el archivo?",
                }
            ],
        },
    },
    "no_information": {
        "summary": "The FAQ does not have the information",
        "value": {"answered": False, "answer": NO_INFORMATION.answer, "sources": []},
    },
}


class QuestionRequest(BaseModel):
    """Only text: the assistant accepts no documents, so an unknown field is an error."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={"examples": [{"question": "¿Qué formato debe tener la foto?"}]},
    )

    question: Annotated[
        Question, Field(description="From 1 to 500 characters, trimmed. No personal data.")
    ]


class SourceResponse(BaseModel):
    id: str
    question: str


class AnswerResponse(BaseModel):
    """`answered` is `false`, without sources, when the FAQ does not have the information."""

    answered: bool
    answer: str
    sources: list[SourceResponse]

    @classmethod
    def from_answer(cls, answer: FaqAnswer) -> Self:
        return cls(
            answered=answer.answered,
            answer=answer.answer,
            sources=[SourceResponse(id=s.id, question=s.question) for s in answer.sources],
        )
