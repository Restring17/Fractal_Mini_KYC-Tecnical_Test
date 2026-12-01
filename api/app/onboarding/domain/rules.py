"""Business rules and flags (RF-VER-06 to RF-VER-11).

A flag sends the attempt to review; only the age rule rejects on its own.
"""

from datetime import date
from enum import StrEnum

from app.onboarding.domain.check_digit import matches_check_digit
from app.onboarding.domain.models import AttemptContext, ExtractedDocument

_ADULT_AGE = 18


class FlagType(StrEnum):
    """Same values as `attempt_flag.flag_type` in the database."""

    EMAIL_MISMATCH = "EMAIL_MISMATCH"
    CHECK_DIGIT_MISMATCH = "CHECK_DIGIT_MISMATCH"
    DOCUMENT_EXPIRED = "DOCUMENT_EXPIRED"
    AGE_UNVERIFIABLE = "AGE_UNVERIFIABLE"
    VALIDITY_UNVERIFIABLE = "VALIDITY_UNVERIFIABLE"


def is_under_age(birth_date: date, attempt_date: date) -> bool:
    """RF-VER-06: the holder has not turned 18 on the attempt date.

    Someone born on 29 February turns 18 on 1 March in a common year.
    """
    age = attempt_date.year - birth_date.year
    if (attempt_date.month, attempt_date.day) < (birth_date.month, birth_date.day):
        age -= 1
    return age < _ADULT_AGE


def raise_flags(document: ExtractedDocument, context: AttemptContext) -> tuple[FlagType, ...]:
    """Return the flags of the attempt, each once, in `FlagType` order."""
    raised: set[FlagType] = set()
    if context.previous_emails - {context.email}:
        raised.add(FlagType.EMAIL_MISMATCH)
    if document.check_digit is not None and not matches_check_digit(
        document.dni, document.check_digit
    ):
        raised.add(FlagType.CHECK_DIGIT_MISMATCH)
    if document.expiry_date is None:
        raised.add(FlagType.VALIDITY_UNVERIFIABLE)
    elif document.expiry_date < context.attempt_date:
        raised.add(FlagType.DOCUMENT_EXPIRED)
    if document.birth_date is None:
        raised.add(FlagType.AGE_UNVERIFIABLE)
    return tuple(flag for flag in FlagType if flag in raised)
