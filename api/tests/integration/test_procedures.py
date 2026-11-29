"""T-12: sp_get_customer_emails and the atomic sp_register_attempt (technical design 5.3)."""

import json
import re
from datetime import date, datetime

import pymysql
import pytest
from pymysql.connections import Connection

pytestmark = pytest.mark.integration

ALL_PASSED = [
    {"type": "CHECK_DIGIT", "passed": 1, "points": 35},
    {"type": "NAME", "passed": 1, "points": 30},
    {"type": "FACE", "passed": 1, "points": 20},
    {"type": "SHARPNESS", "passed": 1, "points": 15},
]
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def register(db: Connection, **overrides: object) -> tuple[str, datetime]:
    params: dict[str, object] = {
        "dni": "41326541",
        "full_name": "ANA QUISPE",
        "birth_date": date(1990, 1, 31),
        "email": "ana@example.com",
        "check_digit": "5",
        "expiry_date": date(2030, 1, 31),
        "sharpness": 781.25,
        "score": 100,
        "status": "VERIFIED",
        "reason_code": "MEETS_VERIFICATION",
        "checks": ALL_PASSED,
        "flags": [],
    } | overrides
    for key in ("checks", "flags"):  # a str is sent as is, to test malformed JSON
        if not isinstance(params[key], str):
            params[key] = json.dumps(params[key])
    with db.cursor() as cursor:
        cursor.execute(
            "CALL sp_register_attempt(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "@public_id, @created_at)",
            tuple(params.values()),
        )
        # Session variables come back as text: cast them like the adapter will.
        cursor.execute("SELECT @public_id, CAST(@created_at AS DATETIME(3))")
        public_id, created_at = cursor.fetchone()  # type: ignore[misc]
    return public_id, created_at  # type: ignore[return-value]


def rows(db: Connection, sql: str, *args: object) -> list[tuple[object, ...]]:
    with db.cursor() as cursor:
        cursor.execute(sql, args)
        return list(cursor.fetchall())


def customer_emails(db: Connection, dni: str) -> list[str]:
    with db.cursor() as cursor:
        cursor.callproc("sp_get_customer_emails", (dni,))
        return [row[0] for row in cursor.fetchall()]


# --- sp_register_attempt ----------------------------------------------------------------------


def test_new_customer_is_created_with_the_attempt_checks_and_flags(db: Connection) -> None:
    public_id, created_at = register(
        db, status="IN_REVIEW", reason_code="FLAGGED", flags=["EMAIL_MISMATCH"]
    )

    assert UUID.match(public_id)
    assert isinstance(created_at, datetime)
    assert rows(db, "SELECT dni, full_name, birth_date FROM customer") == [
        ("41326541", "ANA QUISPE", date(1990, 1, 31))
    ]
    [attempt] = rows(
        db,
        "SELECT email, extracted_full_name, extracted_dni, extracted_check_digit, "
        "extracted_birth_date, extracted_expiry_date, sharpness, score, status, reason_code, "
        "flag_count, created_at FROM verification_attempt WHERE public_id = %s",
        public_id,
    )
    assert attempt[:10] == (
        "ana@example.com",
        "ANA QUISPE",
        "41326541",
        "5",
        date(1990, 1, 31),
        date(2030, 1, 31),
        pytest.approx(781.25),
        100,
        "IN_REVIEW",
        "FLAGGED",
    )
    assert attempt[10:] == (1, created_at)
    assert rows(db, "SELECT check_type, passed, points FROM attempt_check ORDER BY 1") == [
        ("CHECK_DIGIT", 1, 35),
        ("NAME", 1, 30),
        ("FACE", 1, 20),
        ("SHARPNESS", 1, 15),
    ]
    assert rows(db, "SELECT flag_type FROM attempt_flag") == [("EMAIL_MISMATCH",)]


def test_unread_optional_fields_are_stored_as_null(db: Connection) -> None:
    public_id, _ = register(db, birth_date=None, check_digit=None, expiry_date=None)

    assert rows(
        db,
        "SELECT extracted_check_digit, extracted_birth_date, extracted_expiry_date "
        "FROM verification_attempt WHERE public_id = %s",
        public_id,
    ) == [(None, None, None)]


def test_existing_customer_gets_a_new_attempt_without_a_new_row(db: Connection) -> None:
    register(db)
    register(db, email="ana.q@example.com")

    assert rows(db, "SELECT COUNT(*) FROM customer") == [(1,)]
    assert rows(
        db,
        "SELECT COUNT(DISTINCT customer_id), COUNT(*), COUNT(DISTINCT public_id) "
        "FROM verification_attempt",
    ) == [(1, 2, 2)]


def test_a_verified_attempt_overwrites_the_customer_data(db: Connection) -> None:
    register(db, full_name="ANA QUISPF", status="IN_REVIEW", reason_code="FLAGGED")
    register(db, full_name="ANA QUISPE", birth_date=date(1990, 2, 1))

    assert rows(db, "SELECT full_name, birth_date FROM customer") == [
        ("ANA QUISPE", date(1990, 2, 1))
    ]


@pytest.mark.parametrize(
    ("status", "reason"), [("IN_REVIEW", "SCORE_BELOW_VERIFICATION"), ("REJECTED", "LOW_SCORE")]
)
def test_a_non_verified_attempt_never_overwrites_the_customer_data(
    db: Connection, status: str, reason: str
) -> None:
    register(db)
    [(updated_before,)] = rows(db, "SELECT updated_at FROM customer")

    register(db, full_name="X Y", birth_date=None, status=status, reason_code=reason)

    assert rows(db, "SELECT full_name, birth_date, updated_at FROM customer") == [
        ("ANA QUISPE", date(1990, 1, 31), updated_before)
    ]


@pytest.mark.parametrize(
    "overrides",
    [
        {"flags": ["EMAIL_MISMATCH", "NOT_A_FLAG"]},  # fails on the last insert
        {"checks": [{"type": "FACE", "passed": 1}]},  # missing points
        {"checks": [{"type": "FACE", "passed": 0, "points": 20}]},  # check constraint
        {"checks": [*ALL_PASSED, ALL_PASSED[0]]},  # duplicated check
        {"checks": "not json"},
        {"status": "APPROVED"},
    ],
)
def test_nothing_persists_when_any_step_fails(db: Connection, overrides: dict[str, object]) -> None:
    with pytest.raises(pymysql.err.MySQLError):
        register(db, **overrides)

    assert rows(
        db,
        "SELECT (SELECT COUNT(*) FROM customer), (SELECT COUNT(*) FROM verification_attempt), "
        "(SELECT COUNT(*) FROM attempt_check), (SELECT COUNT(*) FROM attempt_flag)",
    ) == [(0, 0, 0, 0)]


def test_a_failed_attempt_does_not_undo_an_earlier_one(db: Connection) -> None:
    register(db)

    with pytest.raises(pymysql.err.MySQLError):
        register(db, flags=["NOT_A_FLAG"])

    assert rows(db, "SELECT COUNT(*) FROM verification_attempt") == [(1,)]


# --- sp_get_customer_emails -------------------------------------------------------------------


def test_customer_emails_are_distinct_and_sorted(db: Connection) -> None:
    register(db, email="zoe@example.com")
    register(db, email="ana@example.com")
    register(db, email="zoe@example.com")
    register(db, dni="10714515", email="other@example.com")

    assert customer_emails(db, "41326541") == ["ana@example.com", "zoe@example.com"]


def test_an_unknown_dni_has_no_emails(db: Connection) -> None:
    assert customer_emails(db, "76543210") == []


@pytest.mark.parametrize(
    "overrides", [{"status": "APPROVED"}, {"flags": ["NOT_A_FLAG"]}, {"full_name": "A" * 151}]
)
def test_a_truncation_reaches_the_caller_as_an_error(
    db: Connection, overrides: dict[str, object]
) -> None:
    # Strict mode raises these with a warning-class SQLSTATE (01000); the handler must still
    # roll back and re-raise them as errors.
    with pytest.raises(pymysql.err.MySQLError, match=r"^\((1265|1406),"):
        register(db, **overrides)

    assert rows(db, "SELECT COUNT(*) FROM customer") == [(0,)]
