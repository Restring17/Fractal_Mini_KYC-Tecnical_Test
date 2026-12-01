"""Reading checks and score (RF-VER-01 to RF-VER-05, ADR-08).

The score measures how much I trust what was read, not the identity of the holder. Each check is
a small object with `evaluate(reading)`: adding one does not touch the score (open/closed).
"""

import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Protocol

from app.onboarding.domain.check_digit import matches_check_digit
from app.onboarding.domain.models import Reading

_NAME_SYMBOLS = frozenset("'\u2019-")  # apostrophe, typographic apostrophe, hyphen
_MIN_NAME_WORDS = 2


class CheckType(StrEnum):
    """Same values as `attempt_check.check_type` in the database."""

    CHECK_DIGIT = "CHECK_DIGIT"
    NAME = "NAME"
    FACE = "FACE"
    SHARPNESS = "SHARPNESS"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Outcome of one check. `max_points` is kept so the UI can show the full breakdown."""

    check_type: CheckType
    passed: bool
    max_points: int

    @property
    def points(self) -> int:
        """Points awarded: the maximum if the check passed, otherwise 0."""
        return self.max_points if self.passed else 0


class Check(Protocol):
    """A deterministic test over a reading, worth a fixed number of points."""

    @property
    def check_type(self) -> CheckType: ...

    @property
    def max_points(self) -> int: ...

    def evaluate(self, reading: Reading) -> CheckResult: ...


class CheckDigitCheck:
    """RF-VER-02: the digit read matches the one computed from the DNI number."""

    check_type = CheckType.CHECK_DIGIT
    max_points = 35

    def evaluate(self, reading: Reading) -> CheckResult:
        document = reading.document
        passed = matches_check_digit(document.dni, document.check_digit)
        return CheckResult(self.check_type, passed, self.max_points)


class NameCheck:
    """RF-VER-03: at least two words made only of letters, apostrophes or hyphens."""

    check_type = CheckType.NAME
    max_points = 30

    def evaluate(self, reading: Reading) -> CheckResult:
        words = unicodedata.normalize("NFC", reading.document.full_name).split()
        passed = len(words) >= _MIN_NAME_WORDS and all(_is_name_word(word) for word in words)
        return CheckResult(self.check_type, passed, self.max_points)


class FaceCheck:
    """RF-VER-04: at least one face was detected in the image."""

    check_type = CheckType.FACE
    max_points = 20

    def evaluate(self, reading: Reading) -> CheckResult:
        return CheckResult(self.check_type, reading.image.face_detected, self.max_points)


class SharpnessCheck:
    """RF-VER-05: the sharpness reaches the configured optimal threshold."""

    check_type = CheckType.SHARPNESS
    max_points = 15

    def __init__(self, optimal_threshold: float) -> None:
        if not math.isfinite(optimal_threshold) or optimal_threshold < 0:
            raise ValueError("The optimal sharpness threshold must be finite and non-negative")
        self._optimal_threshold = optimal_threshold

    def evaluate(self, reading: Reading) -> CheckResult:
        passed = reading.image.sharpness >= self._optimal_threshold
        return CheckResult(self.check_type, passed, self.max_points)


# Weights of the checks, to show the attempts already recorded.
MAX_POINTS: Mapping[CheckType, int] = MappingProxyType(
    {
        check.check_type: check.max_points
        for check in (CheckDigitCheck, NameCheck, FaceCheck, SharpnessCheck)
    }
)


def default_checks(optimal_sharpness: float) -> tuple[Check, ...]:
    """The four RF-VER-01 checks, in the order they are shown and stored."""
    return (CheckDigitCheck(), NameCheck(), FaceCheck(), SharpnessCheck(optimal_sharpness))


def evaluate_checks(reading: Reading, checks: Iterable[Check]) -> tuple[CheckResult, ...]:
    """Run every check on the reading, keeping their order."""
    return tuple(check.evaluate(reading) for check in checks)


def reading_score(results: Sequence[CheckResult]) -> int:
    """RF-VER-01: the score is the sum of the points of the passed checks."""
    return sum(result.points for result in results)


def _is_name_word(word: str) -> bool:
    has_letter = any(char.isalpha() for char in word)
    return has_letter and all(char.isalpha() or char in _NAME_SYMBOLS for char in word)
