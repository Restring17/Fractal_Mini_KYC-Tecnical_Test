"""Input and output of the onboarding API (the OpenAPI contract)."""

from datetime import date, datetime
from typing import Annotated, Self

from email_validator import EmailNotValidError, validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, JsonValue
from pydantic.alias_generators import to_camel
from pydantic_core import PydanticCustomError

from app.onboarding.domain.attempt import RecordedAttempt
from app.onboarding.domain.checks import CheckResult, CheckType
from app.onboarding.domain.evaluation import AttemptStatus, ReasonCode
from app.onboarding.domain.history import (
    AttemptDetail,
    AttemptPage,
    AttemptSummary,
    RecordedCheck,
)
from app.onboarding.domain.models import ExtractedDocument, is_dni_number
from app.onboarding.domain.rules import FlagType


def _normalise_email(value: str) -> str:
    """Trim and lower-case before validating, so that case never raises an email flag.

    Pydantic's `EmailStr` is not used because it also accepts `Ana <ana@example.com>`.
    """
    try:
        return validate_email(value.strip().lower(), check_deliverability=False).normalized
    except EmailNotValidError:
        # Not chained, and with a fixed text: the original message can quote the email.
        raise PydanticCustomError("invalid_email", "The email address is not valid") from None


def _normalise_search(value: str) -> str:
    """Accept a DNI, or an email normalised like the recorded ones, so that it can match them."""
    term = value.strip()
    if is_dni_number(term):
        return term
    try:
        return _normalise_email(term)
    except PydanticCustomError:
        raise PydanticCustomError(
            "invalid_search", "The search must be an 8-digit DNI or an email address"
        ) from None


Email = Annotated[str, AfterValidator(_normalise_email)]
SearchTerm = Annotated[str, AfterValidator(_normalise_search)]

_ATTEMPT_EXAMPLE: dict[str, JsonValue] = {
    "id": "0f8fad5b-d9cb-469f-a165-70867728950e",
    "email": "ana@example.com",
    "status": "VERIFIED",
    "reason": "MEETS_VERIFICATION",
    "score": 100,
    "checks": [
        {"type": "CHECK_DIGIT", "passed": True, "points": 35, "maxPoints": 35},
        {"type": "NAME", "passed": True, "points": 30, "maxPoints": 30},
        {"type": "FACE", "passed": True, "points": 20, "maxPoints": 20},
        {"type": "SHARPNESS", "passed": True, "points": 15, "maxPoints": 15},
    ],
    "flags": [],
    "document": {
        "fullName": "ANA QUISPE",
        "dni": "41326541",
        "checkDigit": "5",
        "birthDate": "1990-01-31",
        "expiryDate": "2030-01-31",
    },
    "createdAt": "2026-11-29T15:30:00.250000Z",
}
_IN_REVIEW_EXAMPLE: dict[str, JsonValue] = {
    **_ATTEMPT_EXAMPLE,
    "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "status": "IN_REVIEW",
    "reason": "FLAGGED",
    "score": 65,
    "checks": [
        {"type": "CHECK_DIGIT", "passed": False, "points": 0, "maxPoints": 35},
        {"type": "NAME", "passed": True, "points": 30, "maxPoints": 30},
        {"type": "FACE", "passed": True, "points": 20, "maxPoints": 20},
        {"type": "SHARPNESS", "passed": True, "points": 15, "maxPoints": 15},
    ],
    "flags": ["CHECK_DIGIT_MISMATCH"],
    "document": {
        "fullName": "ANA QUISPE",
        "dni": "41326541",
        "checkDigit": "1",
        "birthDate": "1990-01-31",
        "expiryDate": "2030-01-31",
    },
    "createdAt": "2026-11-28T09:00:00Z",
}
_REJECTED_EXAMPLE: dict[str, JsonValue] = {
    **_ATTEMPT_EXAMPLE,
    "id": "3f333df6-90a4-4fda-8dd3-9485d27cee36",
    "status": "REJECTED",
    "reason": "UNDER_AGE",
    "document": {
        "fullName": "ANA QUISPE",
        "dni": "41326541",
        "checkDigit": "5",
        "birthDate": "2010-01-31",
        "expiryDate": "2030-01-31",
    },
}
_SUMMARY_EXAMPLE: dict[str, JsonValue] = {
    "id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "createdAt": "2026-11-28T09:00:00Z",
    "email": "ana@example.com",
    "fullName": "ANA QUISPE",
    "dni": "41326541",
    "score": 65,
    "status": "IN_REVIEW",
    "flagCount": 1,
}


# Made-up data. A test checks that the rules give each of these results.
VERIFICATION_EXAMPLES: dict[str, JsonValue] = {
    "verified": {"summary": "Verified: every check passed", "value": _ATTEMPT_EXAMPLE},
    "in_review": {"summary": "In review: one flag was raised", "value": _IN_REVIEW_EXAMPLE},
    "rejected": {
        "summary": "Rejected: the holder is under age, even with the highest score",
        "value": _REJECTED_EXAMPLE,
    },
}
PAGE_EXAMPLES: dict[str, JsonValue] = {
    "page": {
        "summary": "A page with one attempt",
        "value": {"items": [_SUMMARY_EXAMPLE], "page": 1, "pageSize": 20, "total": 1},
    },
    "empty": {
        "summary": "No attempt matches the filters",
        "value": {"items": [], "page": 1, "pageSize": 20, "total": 0},
    },
}
DETAIL_EXAMPLES: dict[str, JsonValue] = {
    "detail": {
        "summary": "An attempt and the customer's other one",
        "value": {**_ATTEMPT_EXAMPLE, "otherAttempts": [_SUMMARY_EXAMPLE]},
    }
}


class _Response(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class CheckResponse(_Response):
    type: CheckType
    passed: bool
    points: int
    max_points: int

    @classmethod
    def from_check(cls, check: CheckResult | RecordedCheck) -> Self:
        return cls(
            type=check.check_type,
            passed=check.passed,
            points=check.points,
            max_points=check.max_points,
        )


class DocumentResponse(_Response):
    """Data read from the document. `null` means that the field could not be read."""

    full_name: str
    dni: str
    check_digit: str | None
    birth_date: date | None
    expiry_date: date | None

    @classmethod
    def from_document(cls, document: ExtractedDocument) -> Self:
        return cls(
            full_name=document.full_name,
            dni=document.dni,
            check_digit=document.check_digit,
            birth_date=document.birth_date,
            expiry_date=document.expiry_date,
        )


class _AttemptResponse(_Response):
    id: str
    email: str
    status: AttemptStatus
    reason: ReasonCode
    score: int
    checks: list[CheckResponse]
    flags: list[FlagType]
    document: DocumentResponse
    created_at: datetime


class VerificationResponse(_AttemptResponse):
    """A recorded attempt. `createdAt` is in UTC."""

    @classmethod
    def from_recorded(cls, recorded: RecordedAttempt) -> Self:
        attempt = recorded.attempt
        evaluation = attempt.evaluation
        return cls(
            id=recorded.public_id,
            email=attempt.email,
            status=evaluation.status,
            reason=evaluation.reason,
            score=evaluation.score,
            checks=[CheckResponse.from_check(check) for check in evaluation.checks],
            flags=list(evaluation.flags),
            document=DocumentResponse.from_document(attempt.reading.document),
            created_at=recorded.created_at,
        )


class AttemptSummaryResponse(_Response):
    """One row of the history. `createdAt` is in UTC."""

    id: str
    created_at: datetime
    email: str
    full_name: str
    dni: str
    score: int
    status: AttemptStatus
    flag_count: int

    @classmethod
    def from_summary(cls, summary: AttemptSummary) -> Self:
        return cls(
            id=summary.public_id,
            created_at=summary.created_at,
            email=summary.email,
            full_name=summary.full_name,
            dni=summary.dni,
            score=summary.score,
            status=summary.status,
            flag_count=summary.flag_count,
        )


class AttemptPageResponse(_Response):
    """One page of the history. `total` counts every attempt that matches the filters."""

    items: list[AttemptSummaryResponse]
    page: int
    page_size: int
    total: int

    @classmethod
    def from_page(cls, found: AttemptPage, *, page: int, page_size: int) -> Self:
        return cls(
            items=[AttemptSummaryResponse.from_summary(item) for item in found.items],
            page=page,
            page_size=page_size,
            total=found.total,
        )


class AttemptDetailResponse(_AttemptResponse):
    """A recorded attempt and the customer's other ones, newest first.

    `document` is what was read in this attempt. `maxPoints` is the current weight of each check.
    """

    other_attempts: list[AttemptSummaryResponse]

    @classmethod
    def from_detail(cls, detail: AttemptDetail) -> Self:
        return cls(
            id=detail.public_id,
            email=detail.email,
            status=detail.status,
            reason=detail.reason,
            score=detail.score,
            checks=[CheckResponse.from_check(check) for check in detail.checks],
            flags=list(detail.flags),
            document=DocumentResponse.from_document(detail.document),
            created_at=detail.created_at,
            other_attempts=[
                AttemptSummaryResponse.from_summary(other) for other in detail.other_attempts
            ],
        )
