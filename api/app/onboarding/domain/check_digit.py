"""DNI check digit (RF-VER-02, ADR-11).

RENIEC does not publish the algorithm. This is the community lookup-table variant of a weighted
modulo 11: it matched 3 out of 3 real DNIs and the DNIe 2.0 specimen. It catches misreadings,
not forgeries, and a mismatch only sends the attempt to review.
"""

from app.onboarding.domain.models import is_dni_number

_WEIGHTS = (3, 2, 7, 6, 5, 4, 3, 2)
_TABLE = "67890112345"


def compute_check_digit(dni: str) -> str:
    """Return the check digit for an 8-digit DNI number.

    Raises:
        ValueError: if `dni` is not exactly 8 ASCII digits.
    """
    if not is_dni_number(dni):
        raise ValueError("A DNI number must be exactly 8 digits")
    total = sum(int(digit) * weight for digit, weight in zip(dni, _WEIGHTS, strict=True))
    index = (11 - total % 11) % 11
    return _TABLE[index]


def matches_check_digit(dni: str, check_digit: str | None) -> bool:
    """Tell whether the digit read from the card matches the computed one (unread never matches)."""
    return check_digit is not None and compute_check_digit(dni) == check_digit
