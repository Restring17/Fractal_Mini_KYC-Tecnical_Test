"""HTTP layer of onboarding: multipart input, status codes and errors. No rules (RNF-18)."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, File, Form, Request, UploadFile, status

from app.onboarding.domain.errors import (
    BlurryImageError,
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    UnreadableDocumentNumberError,
    UnsupportedImageError,
)
from app.onboarding.schemas import Email, VerificationResponse
from app.onboarding.service import VerifyIdentity
from app.onboarding.uploads import MAX_DOCUMENT_BYTES, FileTooLargeError, LimitedUploadRoute
from app.shared.problems import (
    INTERNAL_ERROR,
    REQUEST_ERROR,
    VALIDATION_ERROR,
    Problem,
    ProblemResponse,
    problem_response,
    problem_responses,
)
from app.shared.rate_limit import RATE_LIMITED_RESPONSES

_logger = logging.getLogger(__name__)

# Gemini's free tier counts requests per minute, so an immediate retry would fail again.
_RETRY_AFTER_SECONDS = "30"

AI_UNAVAILABLE = Problem(
    503, "ai_unavailable", "The document reading service is not available. Try again later."
)
# `PersistenceError` is not here: like any unexpected error, it ends in `internal_error`.
_PROBLEMS: dict[type[Exception], Problem] = {
    FileTooLargeError: Problem(413, "file_too_large", "The file is larger than 5 MB."),
    UnsupportedImageError: Problem(
        415, "unsupported_format", "The file is not a JPG or PNG image that can be processed."
    ),
    BlurryImageError: Problem(422, "blurry_image", "The image is too blurry to be read."),
    DocumentNotRecognizedError: Problem(
        422, "document_not_recognized", "The image does not show the front of a Peruvian DNI."
    ),
    UnreadableDocumentNumberError: Problem(
        422, "unreadable_document_number", "The DNI number could not be read."
    ),
    ExtractionUnavailableError: AI_UNAVAILABLE,
}

router = APIRouter(prefix="/api/v1", tags=["onboarding"], route_class=LimitedUploadRoute)


def get_verify_identity(request: Request) -> VerifyIdentity:
    """FastAPI dependency: the use case created by the composition root."""
    verify_identity: VerifyIdentity = request.app.state.verify_identity
    return verify_identity


@router.post(
    "/verifications",
    status_code=status.HTTP_201_CREATED,
    summary="Verify an identity document",
    responses=problem_responses(
        REQUEST_ERROR, VALIDATION_ERROR, *_PROBLEMS.values(), INTERNAL_ERROR
    )
    | RATE_LIMITED_RESPONSES,
)
async def create_verification(
    email: Annotated[Email, Form(description="Contact email, trimmed and lower-cased.")],
    document: Annotated[
        UploadFile, File(description="Front of the DNI: JPG or PNG, 5 MB at most.")
    ],
    verify_identity: Annotated[VerifyIdentity, Depends(get_verify_identity)],
) -> VerificationResponse:
    """Read the document, evaluate it and record the attempt. The image is not stored.

    An attempt rejected by the business rules (under age, low score) is also a `201`, with
    `status: REJECTED`, because it is recorded. With any other status code, read `code`: a `4xx`
    or a `503` means that nothing was recorded.
    """
    content = await document.read(MAX_DOCUMENT_BYTES + 1)
    if len(content) > MAX_DOCUMENT_BYTES:
        raise FileTooLargeError
    return VerificationResponse.from_recorded(await verify_identity(email, content))


def add_error_handlers(app: FastAPI) -> None:
    """Translate the onboarding errors into Problem Details."""
    for error in _PROBLEMS:
        app.add_exception_handler(error, _handle_error)


async def _handle_error(_: Request, error: Exception) -> ProblemResponse:
    problem = _PROBLEMS[type(error)]
    if problem is not AI_UNAVAILABLE:
        return problem_response(problem)
    # Its message names the cause and never holds personal data.
    _logger.warning("Document extraction unavailable: %s", error)
    return problem_response(problem, headers={"Retry-After": _RETRY_AFTER_SECONDS})
