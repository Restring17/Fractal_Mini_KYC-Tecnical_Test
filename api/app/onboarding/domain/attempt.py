"""One evaluated submission, before and after it is recorded."""

from dataclasses import dataclass
from datetime import datetime

from app.onboarding.domain.evaluation import Evaluation
from app.onboarding.domain.models import Reading


@dataclass(frozen=True, slots=True)
class Attempt:
    """What is recorded (RF-REG-01). The image is not part of it (RF-REG-06)."""

    email: str
    reading: Reading
    evaluation: Evaluation


@dataclass(frozen=True, slots=True)
class RecordedAttempt:
    """An attempt with the ID and the UTC timestamp given by the database."""

    attempt: Attempt
    public_id: str
    created_at: datetime
