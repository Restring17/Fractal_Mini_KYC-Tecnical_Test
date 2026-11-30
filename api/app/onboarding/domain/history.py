"""Recorded attempts, as the operator reads them (UC-02).

They are not rebuilt as `RecordedAttempt`: the image measurements are not fully stored, and the
recorded points must not change if the weights do.
"""

from dataclasses import dataclass
from datetime import datetime

from app.onboarding.domain.checks import MAX_POINTS, CheckType
from app.onboarding.domain.evaluation import AttemptStatus, ReasonCode
from app.onboarding.domain.models import ExtractedDocument
from app.onboarding.domain.rules import FlagType


@dataclass(frozen=True, slots=True)
class AttemptSummary:
    """One row of the list (RF-OPE-02)."""

    public_id: str
    created_at: datetime
    email: str
    full_name: str
    dni: str
    score: int
    status: AttemptStatus
    flag_count: int


@dataclass(frozen=True, slots=True)
class AttemptPage:
    """Some attempts, and how many match the filters in total."""

    items: tuple[AttemptSummary, ...]
    total: int


@dataclass(frozen=True, slots=True)
class RecordedCheck:
    """A check with the points it was given when the attempt was recorded."""

    check_type: CheckType
    passed: bool
    points: int

    @property
    def max_points(self) -> int:
        """Current weight of the check, because the maximum is not recorded.

        If the weights change, the earlier attempts need a migration.
        """
        return MAX_POINTS[self.check_type]


@dataclass(frozen=True, slots=True)
class AttemptDetail:
    """One attempt, with the data read in it and the customer's other attempts."""

    public_id: str
    created_at: datetime
    email: str
    document: ExtractedDocument
    score: int
    status: AttemptStatus
    reason: ReasonCode
    checks: tuple[RecordedCheck, ...]
    flags: tuple[FlagType, ...]
    other_attempts: tuple[AttemptSummary, ...]
