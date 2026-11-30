"""HTTP layer of onboarding: input, status codes and errors. No rules (RNF-18)."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    File,
    Form,
    Path,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)

from app.onboarding.domain.errors import (
    AttemptNotFoundError,
    BlurryImageError,
    DocumentNotRecognizedError,
    ExtractionUnavailableError,
    UnreadableDocumentNumberError,
    UnsupportedImageError,
)
from app.onboarding.domain.evaluation import AttemptStatus
from app.onboarding.schemas import (
    AttemptDetailResponse,
    AttemptPageResponse,
    Email,
    SearchTerm,
    VerificationResponse,
)
from app.onboarding.service import PAGE_SIZE, GetAttemptDetail, ListAttempts, VerifyIdentity
from app.onboarding.uploads import MAX_DOCUMENT_BYTES, FileTooLargeError, LimitedUploadRoute
from app.shared.problems import (
    INTERNAL_ERROR,
    NOT_FOUND,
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

# Without a maximum, a huge page would overflow the offset and end in a 500.
_MAX_PAGE = 10_000

AI_UNAVAILABLE = Problem(
    503, "ai_unavailable", "The document reading service is not available. Try again later."
)
# `PersistenceError` is not here: like any unexpected error, it ends in `internal_error`.
_SUBMISSION_PROBLEMS: dict[type[Exception], Problem] = {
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
_PROBLEMS = _SUBMISSION_PROBLEMS | {AttemptNotFoundError: NOT_FOUND}

router = APIRouter(prefix="/api/v1", tags=["onboarding"], route_class=LimitedUploadRoute)


def get_verify_identity(request: Request) -> VerifyIdentity:
    """FastAPI dependency: the use case created by the composition root."""
    verify_identity: VerifyIdentity = request.app.state.verify_identity
    return verify_identity


def get_list_attempts(request: Request) -> ListAttempts:
    """FastAPI dependency: the use case created by the composition root."""
    list_attempts: ListAttempts = request.app.state.list_attempts
    return list_attempts


def get_attempt_detail(request: Request) -> GetAttemptDetail:
    """FastAPI dependency: the use case created by the composition root."""
    attempt_detail: GetAttemptDetail = request.app.state.get_attempt_detail
    return attempt_detail


def forbid_caching(response: Response) -> None:
    """FastAPI dependency: the answer has personal data, so nothing may keep a copy."""
    response.headers["Cache-Control"] = "no-store"


@router.post(
    "/verifications",
    status_code=status.HTTP_201_CREATED,
    summary="Verify an identity document",
    responses=problem_responses(
        REQUEST_ERROR, VALIDATION_ERROR, *_SUBMISSION_PROBLEMS.values(), INTERNAL_ERROR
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


@router.get(
    "/verifications",
    summary="List the recorded attempts",
    dependencies=[Depends(forbid_caching)],
    responses=problem_responses(VALIDATION_ERROR, INTERNAL_ERROR),
)
async def list_verifications(
    list_attempts: Annotated[ListAttempts, Depends(get_list_attempts)],
    attempt_status: Annotated[
        AttemptStatus | None, Query(alias="status", description="Only attempts with this status.")
    ] = None,
    q: Annotated[
        SearchTerm | None, Query(description="Exact search by DNI (8 digits) or email.")
    ] = None,
    page: Annotated[int, Query(ge=1, le=_MAX_PAGE)] = 1,
) -> AttemptPageResponse:
    """Return 20 attempts per page, newest first. An attempt must match all the filters.

    A page after the last one is a `200` without `items`, and `total` is still the real one.
    """
    found = await list_attempts(status=attempt_status, search=q, page=page)
    return AttemptPageResponse.from_page(found, page=page, page_size=PAGE_SIZE)


@router.get(
    "/verifications/{publicId}",
    summary="Get an attempt and the customer's other ones",
    dependencies=[Depends(forbid_caching)],
    responses=problem_responses(VALIDATION_ERROR, NOT_FOUND, INTERNAL_ERROR),
)
async def get_verification(
    public_id: Annotated[UUID, Path(alias="publicId", description="The `id` of the attempt.")],
    attempt_detail: Annotated[GetAttemptDetail, Depends(get_attempt_detail)],
) -> AttemptDetailResponse:
    """Return the checks, flags and reason of an attempt, with the data read in it."""
    return AttemptDetailResponse.from_detail(await attempt_detail(str(public_id)))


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
