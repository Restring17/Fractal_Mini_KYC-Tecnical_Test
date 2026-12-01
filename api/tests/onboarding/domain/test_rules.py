from datetime import date

import pytest

from app.onboarding.domain.models import AttemptContext, ExtractedDocument
from app.onboarding.domain.rules import FlagType, is_under_age, raise_flags

ATTEMPT_DATE = date(2026, 11, 30)
EMAIL = "ana@example.com"


def make_document(
    *,
    dni: str = "41326541",
    check_digit: str | None = "5",
    birth_date: date | None = date(1990, 1, 31),
    expiry_date: date | None = date(2030, 1, 31),
) -> ExtractedDocument:
    return ExtractedDocument(
        full_name="ANA QUISPE",
        dni=dni,
        check_digit=check_digit,
        birth_date=birth_date,
        expiry_date=expiry_date,
    )


def make_context(
    *, email: str = EMAIL, previous_emails: frozenset[str] = frozenset()
) -> AttemptContext:
    return AttemptContext(email=email, previous_emails=previous_emails, attempt_date=ATTEMPT_DATE)


# --- Age (RF-VER-06) --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("birth_date", "under_age"),
    [
        (date(2008, 11, 30), False),  # turns 18 on the attempt date
        (date(2008, 12, 1), True),  # turns 18 tomorrow
        (date(2008, 12, 31), True),  # later month, same year
        (date(2008, 11, 29), False),  # turned 18 yesterday
        (date(2008, 10, 31), False),  # earlier month, same year
        (date(1990, 1, 31), False),
        (date(1990, 12, 15), False),  # adult whose birthday has not come yet this year
        (date(2007, 12, 1), False),  # 19th birthday tomorrow: still 18
        (date(2020, 1, 1), True),
        (date(2027, 1, 1), True),  # birth date after the attempt date
    ],
)
def test_under_age_compares_the_18th_birthday_with_the_attempt_date(
    birth_date: date, under_age: bool
) -> None:
    assert is_under_age(birth_date, ATTEMPT_DATE) is under_age


@pytest.mark.parametrize(
    ("attempt_date", "under_age"),
    [(date(2026, 2, 28), True), (date(2026, 3, 1), False), (date(2028, 2, 29), False)],
)
def test_someone_born_on_29_february_turns_18_on_1_march_in_a_common_year(
    attempt_date: date, under_age: bool
) -> None:
    assert is_under_age(date(2008, 2, 29), attempt_date) is under_age


# --- Flags (RF-VER-07 to RF-VER-11) -----------------------------------------------------------


def test_a_clean_attempt_raises_no_flags() -> None:
    assert raise_flags(make_document(), make_context()) == ()


def test_expired_document_is_flagged() -> None:
    flags = raise_flags(make_document(expiry_date=date(2026, 11, 29)), make_context())

    assert flags == (FlagType.DOCUMENT_EXPIRED,)


def test_a_document_expiring_on_the_attempt_date_is_still_valid() -> None:
    assert raise_flags(make_document(expiry_date=ATTEMPT_DATE), make_context()) == ()


def test_a_different_previous_email_is_flagged() -> None:
    context = make_context(previous_emails=frozenset({EMAIL, "other@example.com"}))

    assert raise_flags(make_document(), context) == (FlagType.EMAIL_MISMATCH,)


def test_the_same_previous_email_is_not_flagged() -> None:
    context = make_context(previous_emails=frozenset({EMAIL}))

    assert raise_flags(make_document(), context) == ()


def test_a_check_digit_that_does_not_match_is_flagged() -> None:
    document = make_document(dni="10714515", check_digit="4")

    assert raise_flags(document, make_context()) == (FlagType.CHECK_DIGIT_MISMATCH,)


def test_an_unread_check_digit_is_not_a_mismatch() -> None:
    # The check digit check already loses its 35 points; "mismatch" would mislead the operator.
    assert raise_flags(make_document(check_digit=None), make_context()) == ()


def test_missing_birth_date_is_flagged() -> None:
    flags = raise_flags(make_document(birth_date=None), make_context())

    assert flags == (FlagType.AGE_UNVERIFIABLE,)


def test_missing_expiry_date_is_flagged() -> None:
    flags = raise_flags(make_document(expiry_date=None), make_context())

    assert flags == (FlagType.VALIDITY_UNVERIFIABLE,)


def test_every_flag_is_raised_once_in_a_stable_order() -> None:
    document = make_document(dni="10714515", check_digit="4", birth_date=None, expiry_date=None)
    context = make_context(previous_emails=frozenset({"other@example.com"}))

    assert raise_flags(document, context) == (
        FlagType.EMAIL_MISMATCH,
        FlagType.CHECK_DIGIT_MISMATCH,
        FlagType.AGE_UNVERIFIABLE,
        FlagType.VALIDITY_UNVERIFIABLE,
    )


def test_flag_types_match_the_database_enum() -> None:
    assert [member.value for member in FlagType] == [
        "EMAIL_MISMATCH",
        "CHECK_DIGIT_MISMATCH",
        "DOCUMENT_EXPIRED",
        "AGE_UNVERIFIABLE",
        "VALIDITY_UNVERIFIABLE",
    ]
