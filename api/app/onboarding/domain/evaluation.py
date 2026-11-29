"""Status decision (RF-VER-12 to RF-VER-17, ADR-08).

One pure function with explicit precedence: rejecting business rule > low score > flags >
verified. There are no transitions, so a state machine would add nothing.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.onboarding.domain.checks import Check, CheckResult, evaluate_checks, reading_score
from app.onboarding.domain.models import AttemptContext, Reading
from app.onboarding.domain.rules import FlagType, is_under_age, raise_flags

_MAX_SCORE = 100


class AttemptStatus(StrEnum):
    """Same values as `verification_attempt.status` in the database."""

    VERIFIED = "VERIFIED"
    IN_REVIEW = "IN_REVIEW"
    REJECTED = "REJECTED"


class ReasonCode(StrEnum):
    """Why the status was assigned (RF-VER-17); stored in `verification_attempt.reason_code`."""

    UNDER_AGE = "UNDER_AGE"
    LOW_SCORE = "LOW_SCORE"
    FLAGGED = "FLAGGED"
    SCORE_BELOW_VERIFICATION = "SCORE_BELOW_VERIFICATION"
    MEETS_VERIFICATION = "MEETS_VERIFICATION"


@dataclass(frozen=True, slots=True)
class StatusThresholds:
    """Score thresholds (RF-VER-12, RF-VER-13, RF-VER-15), read from settings (RF-VER-18)."""

    rejection: int = 60
    verification: int = 85

    def __post_init__(self) -> None:
        if not 0 <= self.rejection <= self.verification <= _MAX_SCORE:
            raise ValueError(
                "The score thresholds must satisfy 0 <= rejection <= verification <= 100"
            )


@dataclass(frozen=True, slots=True)
class Evaluation:
    """Everything the attempt records about its decision (RF-REG-01)."""

    checks: tuple[CheckResult, ...]
    score: int
    flags: tuple[FlagType, ...]
    status: AttemptStatus
    reason: ReasonCode


def decide_status(
    *,
    under_age: bool,
    score: int,
    flags: Sequence[FlagType],
    thresholds: StatusThresholds,
) -> tuple[AttemptStatus, ReasonCode]:
    """Apply the RF-VER-16 precedence and return the status with its reason."""
    if under_age:
        return AttemptStatus.REJECTED, ReasonCode.UNDER_AGE
    if score < thresholds.rejection:
        return AttemptStatus.REJECTED, ReasonCode.LOW_SCORE
    if flags:
        return AttemptStatus.IN_REVIEW, ReasonCode.FLAGGED
    if score < thresholds.verification:
        return AttemptStatus.IN_REVIEW, ReasonCode.SCORE_BELOW_VERIFICATION
    return AttemptStatus.VERIFIED, ReasonCode.MEETS_VERIFICATION


def evaluate_attempt(
    reading: Reading,
    context: AttemptContext,
    *,
    checks: Iterable[Check],
    thresholds: StatusThresholds,
) -> Evaluation:
    """Run the checks, the rules and the status decision for one attempt."""
    results = evaluate_checks(reading, checks)
    score = reading_score(results)
    flags = raise_flags(reading.document, context)
    birth_date = reading.document.birth_date
    under_age = birth_date is not None and is_under_age(birth_date, context.attempt_date)
    status, reason = decide_status(
        under_age=under_age, score=score, flags=flags, thresholds=thresholds
    )
    return Evaluation(checks=results, score=score, flags=flags, status=status, reason=reason)
