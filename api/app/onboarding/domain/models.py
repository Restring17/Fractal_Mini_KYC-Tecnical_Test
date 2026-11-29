"""What the domain knows about one submission: the fields read and the image measurements."""

import math
from dataclasses import dataclass
from datetime import date

_DNI_LENGTH = 8
_ASCII_DIGITS = frozenset("0123456789")


def is_dni_number(value: str) -> bool:
    """Tell whether `value` is exactly 8 ASCII digits (other Unicode digits are not accepted)."""
    return len(value) == _DNI_LENGTH and _ASCII_DIGITS.issuperset(value)


@dataclass(frozen=True, slots=True)
class ExtractedDocument:
    """Fields read from the front of the DNI. `None` means the field could not be read."""

    full_name: str
    dni: str
    check_digit: str | None = None
    birth_date: date | None = None
    expiry_date: date | None = None

    def __post_init__(self) -> None:
        if not is_dni_number(self.dni):
            raise ValueError("A DNI number must be exactly 8 digits")
        if self.check_digit is not None and len(self.check_digit) != 1:
            raise ValueError("The check digit must be one character")


@dataclass(frozen=True, slots=True)
class ImageAnalysis:
    """Deterministic measurements of the image (Laplacian variance and face detection)."""

    sharpness: float
    face_detected: bool

    def __post_init__(self) -> None:
        if not math.isfinite(self.sharpness) or self.sharpness < 0:
            raise ValueError("The sharpness must be a finite, non-negative number")


@dataclass(frozen=True, slots=True)
class Reading:
    """Everything the checks evaluate for one submission."""

    document: ExtractedDocument
    image: ImageAnalysis


@dataclass(frozen=True, slots=True)
class AttemptContext:
    """What the rules need besides the reading. Emails arrive already normalised."""

    email: str
    previous_emails: frozenset[str]
    attempt_date: date
