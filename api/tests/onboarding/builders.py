"""Domain objects with valid defaults for the onboarding tests."""

from datetime import date

from app.onboarding.domain.attempt import Attempt
from app.onboarding.domain.checks import CheckResult, CheckType
from app.onboarding.domain.evaluation import AttemptStatus, Evaluation, ReasonCode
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


def attempt(
    email: str = "ana@example.com",
    document: ExtractedDocument = DOCUMENT,
    image: ImageAnalysis = IMAGE,
    evaluation: Evaluation = EVALUATION,
) -> Attempt:
    return Attempt(email=email, reading=Reading(document, image), evaluation=evaluation)
