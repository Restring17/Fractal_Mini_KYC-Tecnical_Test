"""Domain objects with valid defaults for the onboarding tests."""

from datetime import UTC, date, datetime

from app.onboarding.domain.attempt import Attempt
from app.onboarding.domain.checks import CheckResult, CheckType
from app.onboarding.domain.evaluation import AttemptStatus, Evaluation, ReasonCode
from app.onboarding.domain.history import AttemptDetail, AttemptSummary, RecordedCheck
from app.onboarding.domain.models import ExtractedDocument, ImageAnalysis, Reading
from app.onboarding.domain.rules import FlagType

# Specimen number published by RENIEC, with its real check digit.
DOCUMENT = ExtractedDocument(
    full_name="ANA QUISPE",
    dni="41326541",
    check_digit="5",
    birth_date=date(1990, 1, 31),
    expiry_date=date(2099, 1, 31),
)
IMAGE = ImageAnalysis(sharpness=781.25, face_detected=True)
EVALUATION = Evaluation(
    checks=(
        CheckResult(CheckType.CHECK_DIGIT, True, 35),
        CheckResult(CheckType.NAME, True, 30),
        CheckResult(CheckType.FACE, False, 20),
        CheckResult(CheckType.SHARPNESS, True, 15),
    ),
    score=80,
    flags=(FlagType.EMAIL_MISMATCH, FlagType.DOCUMENT_EXPIRED),
    status=AttemptStatus.IN_REVIEW,
    reason=ReasonCode.FLAGGED,
)

# Same submission as `attempt()`, read back from the database.
SUMMARY = AttemptSummary(
    public_id="0f8fad5b-d9cb-469f-a165-70867728950e",
    created_at=datetime(2026, 11, 29, 15, 30, 0, 250_000, tzinfo=UTC),
    email="ana@example.com",
    full_name="ANA QUISPE",
    dni="41326541",
    score=80,
    status=AttemptStatus.IN_REVIEW,
    flag_count=2,
)
OTHER_SUMMARY = AttemptSummary(
    public_id="7c9e6679-7425-40de-944b-e07fc1f90ae7",
    created_at=datetime(2026, 11, 28, 9, 0, tzinfo=UTC),
    email="a.quispe@example.com",
    full_name="ANA QUISPE",
    dni="41326541",
    score=100,
    status=AttemptStatus.VERIFIED,
    flag_count=0,
)
DETAIL = AttemptDetail(
    public_id=SUMMARY.public_id,
    created_at=SUMMARY.created_at,
    email=SUMMARY.email,
    document=DOCUMENT,
    score=80,
    status=AttemptStatus.IN_REVIEW,
    reason=ReasonCode.FLAGGED,
    checks=(
        RecordedCheck(CheckType.CHECK_DIGIT, True, 35),
        RecordedCheck(CheckType.NAME, True, 30),
        RecordedCheck(CheckType.FACE, False, 0),
        RecordedCheck(CheckType.SHARPNESS, True, 15),
    ),
    flags=(FlagType.EMAIL_MISMATCH, FlagType.DOCUMENT_EXPIRED),
    other_attempts=(OTHER_SUMMARY,),
)


def attempt(
    email: str = "ana@example.com",
    document: ExtractedDocument = DOCUMENT,
    image: ImageAnalysis = IMAGE,
    evaluation: Evaluation = EVALUATION,
) -> Attempt:
    return Attempt(email=email, reading=Reading(document, image), evaluation=evaluation)
