"""HTTP layer of the FAQ assistant: input, status codes and errors. No rules (RNF-18)."""

import logging
from collections.abc import Callable, Coroutine
from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.routing import APIRoute

from app.faq_chat.errors import AssistantUnavailableError
from app.faq_chat.schemas import ANSWER_EXAMPLES, AnswerResponse, QuestionRequest
from app.faq_chat.service import AskQuestion
from app.shared.body_limit import limit_body
from app.shared.problems import (
    INTERNAL_ERROR,
    REQUEST_ERROR,
    VALIDATION_ERROR,
    FieldError,
    Problem,
    ProblemResponse,
    problem_response,
    problem_responses,
)
from app.shared.rate_limit import RATE_LIMITED_RESPONSES

_logger = logging.getLogger(__name__)

# 500 characters take 6 KB at most, when all of them are escaped as surrogate pairs.
_MAX_REQUEST_BYTES = 16 * 1024

# Also the wait between two attempts to compute the embeddings of the entries.
_RETRY_AFTER_SECONDS = "30"

# The same code as in onboarding: each view has its own message for it.
ASSISTANT_UNAVAILABLE = Problem(
    503,
    "ai_unavailable",
    "The assistant is not available. Try again later.",
    retry_after=True,
)


class _LimitedRoute(APIRoute):
    """Stop reading the body at the limit, before FastAPI parses it."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def handle_limited(request: Request) -> Response:
            return await handle(limit_body(request, _MAX_REQUEST_BYTES, lambda: HTTPException(413)))

        return handle_limited


router = APIRouter(prefix="/api/v1/faq", tags=["faq"], route_class=_LimitedRoute)


def get_ask_question(request: Request) -> AskQuestion:
    """FastAPI dependency: the use case created by the composition root."""
    ask_question: AskQuestion = request.app.state.ask_question
    return ask_question


@router.post(
    "/questions",
    summary="Ask the FAQ assistant",
    response_description="An answer with its sources, or a fixed text without information.",
    responses={status.HTTP_200_OK: {"content": {"application/json": {"examples": ANSWER_EXAMPLES}}}}
    | problem_responses(
        REQUEST_ERROR,
        replace(REQUEST_ERROR, status=413),
        VALIDATION_ERROR,
        ASSISTANT_UNAVAILABLE,
        INTERNAL_ERROR,
        invalid=FieldError(field="question", message="String should have at least 1 character"),
    )
    | RATE_LIMITED_RESPONSES,
)
async def ask(
    body: QuestionRequest,
    response: Response,
    ask_question: Annotated[AskQuestion, Depends(get_ask_question)],
) -> AnswerResponse:
    """Answer a question using only the FAQ entries found for it, which are the `sources`.

    The question is trimmed and is not stored, but it is sent to Gemini, so it must not have
    personal data. If the FAQ does not have the information, the answer is also a `200`, with
    `answered: false`.
    """
    response.headers["Cache-Control"] = "no-store"
    return AnswerResponse.from_answer(await ask_question(body.question))


def add_error_handlers(app: FastAPI) -> None:
    """Translate the errors of the assistant into Problem Details."""
    app.add_exception_handler(AssistantUnavailableError, _handle_unavailable)


async def _handle_unavailable(_: Request, error: Exception) -> ProblemResponse:
    # Its message names the cause and never quotes the question.
    _logger.warning("FAQ assistant unavailable: %s", error)
    return problem_response(ASSISTANT_UNAVAILABLE, headers={"Retry-After": _RETRY_AFTER_SECONDS})
