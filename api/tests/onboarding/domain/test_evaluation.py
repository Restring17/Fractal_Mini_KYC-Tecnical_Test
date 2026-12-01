from datetime import date

import pytest

from app.onboarding.domain.checks import CheckType, default_checks
from app.onboarding.domain.evaluation import (
    AttemptStatus,
    Evaluation,
    ReasonCode,
    StatusThresholds,
    decide_status,
    evaluate_attempt,
)
from app.onboarding.domain.models import (
    AttemptContext,
    ExtractedDocument,
    ImageAnalysis,
    Reading,
)
from app.onboarding.domain.rules import FlagType

THRESHOLDS = StatusThresholds(rejection=60, verification=85)
ATTEMPT_DATE = date(2026, 11, 30)

V = AttemptStatus.VERIFIED
R = AttemptStatus.IN_REVIEW
X = AttemptStatus.REJECTED
FLAG = (FlagType.EMAIL_MISMATCH,)


# --- Truth table (RF-VER-12 to RF-VER-17) -----------------------------------------------------
# Precedence: rejecting business rule > low score > flags > verified (RF-VER-16).


@pytest.mark.parametrize(
    ("under_age", "score", "flags", "status", "reason"),
    [
        # under age wins over everything
        (True, 100, (), X, ReasonCode.UNDER_AGE),
        (True, 0, FLAG, X, ReasonCode.UNDER_AGE),
        # low score: below the rejection threshold, with or without flags
        (False, 59, (), X, ReasonCode.LOW_SCORE),
        (False, 0, FLAG, X, ReasonCode.LOW_SCORE),
        # flags send any non-rejected attempt to review
        (False, 60, FLAG, R, ReasonCode.FLAGGED),
        (False, 100, FLAG, R, ReasonCode.FLAGGED),
        # between both thresholds, no flags
        (False, 60, (), R, ReasonCode.SCORE_BELOW_VERIFICATION),
        (False, 84, (), R, ReasonCode.SCORE_BELOW_VERIFICATION),
        # verified: reaches the verification threshold with no flags
        (False, 85, (), V, ReasonCode.MEETS_VERIFICATION),
        (False, 100, (), V, ReasonCode.MEETS_VERIFICATION),
    ],
)
def test_status_follows_the_precedence_and_records_a_reason(
    under_age: bool,
    score: int,
    flags: tuple[FlagType, ...],
    status: AttemptStatus,
    reason: ReasonCode,
) -> None:
    assert decide_status(under_age=under_age, score=score, flags=flags, thresholds=THRESHOLDS) == (
        status,
        reason,
    )


def test_thresholds_are_not_hard_coded() -> None:
    strict = StatusThresholds(rejection=70, verification=100)

    assert decide_status(under_age=False, score=65, flags=(), thresholds=strict) == (
        X,
        ReasonCode.LOW_SCORE,
    )
    assert decide_status(under_age=False, score=95, flags=(), thresholds=strict) == (
        R,
        ReasonCode.SCORE_BELOW_VERIFICATION,
    )


def test_statuses_match_the_database_enum() -> None:
    assert [member.value for member in AttemptStatus] == ["VERIFIED", "IN_REVIEW", "REJECTED"]


def test_reason_codes_fit_the_database_column() -> None:
    assert all(len(code.value) <= 40 for code in ReasonCode)


# --- Thresholds -------------------------------------------------------------------------------


def test_default_thresholds_are_60_and_85() -> None:
    assert StatusThresholds() == StatusThresholds(rejection=60, verification=85)


@pytest.mark.parametrize(("rejection", "verification"), [(0, 0), (60, 60), (0, 100), (100, 100)])
def test_thresholds_accept_ordered_values_within_the_score_range(
    rejection: int, verification: int
) -> None:
    thresholds = StatusThresholds(rejection=rejection, verification=verification)

    assert (thresholds.rejection, thresholds.verification) == (rejection, verification)


@pytest.mark.parametrize(("rejection", "verification"), [(-1, 85), (60, 101), (86, 85)])
def test_thresholds_reject_values_out_of_range_or_out_of_order(
    rejection: int, verification: int
) -> None:
    with pytest.raises(
        ValueError, match=r"^The score thresholds must satisfy 0 <= rejection <= verification"
    ):
        StatusThresholds(rejection=rejection, verification=verification)


# --- Whole evaluation -------------------------------------------------------------------------


def make_reading(
    *,
    check_digit: str | None = "5",
    birth_date: date | None = date(1990, 1, 31),
    face_detected: bool = True,
    sharpness: float = 781.0,
) -> Reading:
    return Reading(
        document=ExtractedDocument(
            full_name="ANA QUISPE",
            dni="41326541",
            check_digit=check_digit,
            birth_date=birth_date,
            expiry_date=date(2030, 1, 31),
        ),
        image=ImageAnalysis(sharpness=sharpness, face_detected=face_detected),
    )


def make_context(previous_emails: frozenset[str] = frozenset()) -> AttemptContext:
    return AttemptContext(
        email="ana@example.com", previous_emails=previous_emails, attempt_date=ATTEMPT_DATE
    )


def evaluate(reading: Reading, context: AttemptContext | None = None) -> Evaluation:
    return evaluate_attempt(
        reading, context or make_context(), checks=default_checks(120.0), thresholds=THRESHOLDS
    )


def test_a_clean_reading_is_verified_with_its_checks() -> None:
    evaluation = evaluate(make_reading())

    assert evaluation.score == 100
    assert [check.check_type for check in evaluation.checks] == list(CheckType)
    assert evaluation.flags == ()
    assert (evaluation.status, evaluation.reason) == (V, ReasonCode.MEETS_VERIFICATION)


def test_the_dnie3_specimen_goes_to_review_with_the_mismatch_flag() -> None:
    evaluation = evaluate(make_reading(check_digit="4"))

    assert evaluation.score == 65
    assert evaluation.flags == (FlagType.CHECK_DIGIT_MISMATCH,)
    assert (evaluation.status, evaluation.reason) == (R, ReasonCode.FLAGGED)


def test_an_under_age_holder_is_rejected_and_keeps_the_other_flags() -> None:
    reading = make_reading(birth_date=date(2010, 5, 5))
    context = make_context(previous_emails=frozenset({"other@example.com"}))

    evaluation = evaluate(reading, context)

    assert (evaluation.status, evaluation.reason) == (X, ReasonCode.UNDER_AGE)
    assert evaluation.flags == (FlagType.EMAIL_MISMATCH,)


def test_an_unknown_birth_date_is_flagged_not_rejected() -> None:
    evaluation = evaluate(make_reading(birth_date=None))

    assert evaluation.flags == (FlagType.AGE_UNVERIFIABLE,)
    assert evaluation.status is R


def test_a_low_reading_score_is_rejected() -> None:
    # 30 (name) + 15 (sharpness): no check digit and no face
    evaluation = evaluate(make_reading(check_digit=None, face_detected=False))

    assert evaluation.score == 45
    assert (evaluation.status, evaluation.reason) == (X, ReasonCode.LOW_SCORE)


def test_sharpness_alone_never_blocks_verified() -> None:
    evaluation = evaluate(make_reading(sharpness=60.0))

    assert evaluation.score == 85
    assert evaluation.status is V
