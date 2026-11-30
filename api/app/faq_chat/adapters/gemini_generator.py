"""`AnswerGenerator` with Gemini and structured output (ADR-04)."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Annotated

from google import genai
from google.genai import types
from pydantic import BaseModel, ConfigDict, StringConstraints
from pydantic.alias_generators import to_camel

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.models import FaqEntry, GeneratedAnswer
from app.shared.gemini import GeminiUnavailableError, parse_answer, translate_errors

# Sent as the system instruction, apart from the question. Versions and results: PROMPTS.md, 1.2.
_PROMPT = (Path(__file__).parent / "prompts" / "faq_answer.txt").read_text(encoding="utf-8")
# A longer answer is cut off and then rejected.
_MAX_OUTPUT_TOKENS = 512


class _Answer(BaseModel):
    """The answer. Gemini receives it as a schema, and it is validated again on arrival."""

    model_config = ConfigDict(strict=True, extra="forbid", alias_generator=to_camel)

    answered: bool
    answer: Annotated[str, StringConstraints(max_length=1000)]
    source_ids: list[str]


_CONFIG = types.GenerateContentConfig(
    system_instruction=_PROMPT,
    temperature=0,
    max_output_tokens=_MAX_OUTPUT_TOKENS,
    thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL),
    response_mime_type="application/json",
    response_json_schema=_Answer.model_json_schema(),
)


class GeminiAnswerGenerator:
    """Answers a question with one Gemini request, which only holds the question and entries."""

    def __init__(self, client: genai.Client, model: str) -> None:
        self._client = client
        self._model = model

    async def generate(self, question: str, entries: Sequence[FaqEntry]) -> GeneratedAnswer:
        try:
            with translate_errors():
                response = await self._client.aio.models.generate_content(
                    model=self._model, contents=_user_turn(question, entries), config=_CONFIG
                )
            answer = parse_answer(response, _Answer)
        except GeminiUnavailableError as error:
            # Not chained: the error of the API could quote the question.
            raise AssistantUnavailableError(str(error)) from None
        if answer.answered and not answer.answer.strip():
            raise AssistantUnavailableError("Gemini's answer has no text")
        return GeneratedAnswer(answer.answered, answer.answer, tuple(answer.source_ids))


def _user_turn(question: str, entries: Sequence[FaqEntry]) -> str:
    """Build a JSON object, so the question is escaped and cannot add entries."""
    context = [{"id": e.id, "question": e.question, "answer": e.answer} for e in entries]
    return json.dumps({"entries": context, "question": question}, ensure_ascii=False)
