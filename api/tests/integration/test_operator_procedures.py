"""T-21: sp_list_attempts and sp_get_attempt_detail (technical design 5.3)."""

from datetime import date, datetime
from typing import cast

import pymysql
import pytest
from alembic import command
from alembic.config import Config
from pymysql.connections import Connection

from tests.integration.test_procedures import ALL_PASSED, register, rows

pytestmark = pytest.mark.integration

NOON = datetime(2026, 11, 20, 12, 0, 0, 250_000)
OTHER_DNI = "10714515"
UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"


def result_sets(db: Connection, sql: str, *args: object) -> list[list[tuple[object, ...]]]:
    with db.cursor() as cursor:
        cursor.execute(sql, args)
        sets: list[list[tuple[object, ...]]] = []
        while cast(object, cursor.description) is not None:  # the last result of a CALL has no rows
            sets.append(list(cursor.fetchall()))
            cursor.nextset()
    return sets


def list_attempts(
    db: Connection,
    status: str | None = None,
    search: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[object], object]:
    found, [(total,)] = result_sets(
        db, "CALL sp_list_attempts(%s, %s, %s, %s)", status, search, limit, offset
    )
    return [row[0] for row in found], total


def detail(db: Connection, public_id: str) -> list[list[tuple[object, ...]]]:
    return result_sets(db, "CALL sp_get_attempt_detail(%s)", public_id)


def register_at(db: Connection, created_at: datetime, **overrides: object) -> str:
    public_id, _ = register(db, **overrides)
    rows(
        db,
        "UPDATE verification_attempt SET created_at = %s WHERE public_id = %s",
        created_at,
        public_id,
    )
    return public_id


# --- sp_list_attempts -------------------------------------------------------------------------


def test_each_row_has_what_the_operator_sees(db: Connection) -> None:
    public_id = register_at(
        db, NOON, score=80, status="IN_REVIEW", flags=["EMAIL_MISMATCH", "DOCUMENT_EXPIRED"]
    )

    found, total = result_sets(db, "CALL sp_list_attempts(NULL, NULL, 20, 0)")

    assert found == [
        (public_id, NOON, "ana@example.com", "ANA QUISPE", "41326541", 80, "IN_REVIEW", 2)
    ]
    assert total == [(1,)]


def test_without_attempts_the_list_is_empty(db: Connection) -> None:
    assert list_attempts(db) == ([], 0)


def test_the_newest_attempt_is_first_whatever_the_insertion_order(db: Connection) -> None:
    middle = register_at(db, NOON.replace(day=15))
    newest = register_at(db, NOON.replace(day=20))
    oldest = register_at(db, NOON.replace(day=10))

    assert list_attempts(db) == ([newest, middle, oldest], 3)


def test_attempts_with_the_same_timestamp_are_never_repeated_or_skipped(db: Connection) -> None:
    ids = [register_at(db, NOON) for _ in range(5)]

    pages = [list_attempts(db, limit=2, offset=offset) for offset in (0, 2, 4)]

    assert [public_id for page, _ in pages for public_id in page] == ids[::-1]
    assert [total for _, total in pages] == [5, 5, 5]


def test_a_page_after_the_last_one_is_empty_but_keeps_the_total(db: Connection) -> None:
    register(db)

    assert list_attempts(db, offset=199_980) == ([], 1)


@pytest.mark.parametrize("status", ["VERIFIED", "IN_REVIEW", "REJECTED"])
def test_the_status_filter_also_applies_to_the_total(db: Connection, status: str) -> None:
    ids = {s: register(db, status=s)[0] for s in ("VERIFIED", "IN_REVIEW", "REJECTED")}

    assert list_attempts(db, status=status) == ([ids[status]], 1)


def test_a_filtered_list_is_also_paginated_newest_first(db: Connection) -> None:
    ids = [register_at(db, NOON, status="REJECTED") for _ in range(3)]
    register(db)

    assert list_attempts(db, status="REJECTED", limit=2) == ([ids[2], ids[1]], 3)
    assert list_attempts(db, status="REJECTED", limit=2, offset=2) == ([ids[0]], 3)


def test_a_dni_finds_every_attempt_of_that_customer_only(db: Connection) -> None:
    first = register_at(db, NOON.replace(day=10))
    second = register_at(db, NOON, email="a.quispe@example.com")
    register(db, dni=OTHER_DNI)

    assert list_attempts(db, search="41326541") == ([second, first], 2)


def test_an_email_finds_its_attempts_whatever_the_customer(db: Connection) -> None:
    first = register_at(db, NOON.replace(day=10))
    second = register_at(db, NOON, dni=OTHER_DNI)
    register(db, email="luis@example.com")

    assert list_attempts(db, search="ana@example.com") == ([second, first], 2)


@pytest.mark.parametrize(
    "search", ["4132654", "1326541", "ana", "ana@example.co", "%", "4132654_", "76543210"]
)
def test_the_search_is_exact(db: Connection, search: str) -> None:
    register(db)

    assert list_attempts(db, search=search) == ([], 0)


def test_an_email_search_tells_accents_apart(db: Connection) -> None:
    """The collation of the column does not: `jose` = `josé`."""
    plain, _ = register(db, email="jose@example.com")
    accented, _ = register(db, email="josé@example.com")

    assert list_attempts(db, search="jose@example.com") == ([plain], 1)
    assert list_attempts(db, search="josé@example.com") == ([accented], 1)


@pytest.mark.parametrize("search", ["41326541", "ana@example.com"])
def test_the_status_and_the_search_must_both_match(db: Connection, search: str) -> None:
    register(db)
    rejected, _ = register(db, status="REJECTED")
    register(db, dni=OTHER_DNI, email="luis@example.com", status="REJECTED")

    assert list_attempts(db, status="REJECTED", search=search) == ([rejected], 1)


def _rows_read(db: Connection) -> int:
    status = rows(db, "SHOW SESSION STATUS LIKE 'Handler_read%%'")
    return sum(int(str(value)) for _, value in status)


@pytest.mark.parametrize("search", ["10000007", "user7@example.com"])
@pytest.mark.parametrize("status", [None, "VERIFIED"])
def test_a_search_does_not_read_the_whole_table(
    db: Connection, search: str, status: str | None
) -> None:
    """With a plain `OR` of both columns, MySQL scans the table when searching by DNI."""
    for number in range(200):
        register(db, dni=str(10_000_000 + number), email=f"user{number}@example.com")
    rows(db, "ANALYZE TABLE customer, verification_attempt")
    start = _rows_read(db)

    _, total = list_attempts(db, status=status, search=search)

    assert total == 1
    assert _rows_read(db) - start < 50


# --- sp_get_attempt_detail --------------------------------------------------------------------


def test_the_detail_has_four_result_sets(db: Connection) -> None:
    other = register_at(db, NOON.replace(day=10))
    public_id = register_at(
        db,
        NOON,
        score=65,
        status="IN_REVIEW",
        reason_code="FLAGGED",
        # Neither list is in the order of the enum.
        checks=[{"type": "CHECK_DIGIT", "passed": 0, "points": 0}, *ALL_PASSED[:0:-1]],
        flags=["VALIDITY_UNVERIFIABLE", "EMAIL_MISMATCH"],
    )

    assert detail(db, public_id) == [
        [
            (
                public_id,
                NOON,
                "ana@example.com",
                "ANA QUISPE",
                "41326541",
                "5",
                date(1990, 1, 31),
                date(2030, 1, 31),
                65,
                "IN_REVIEW",
                "FLAGGED",
            )
        ],
        [("CHECK_DIGIT", 0, 0), ("NAME", 1, 30), ("FACE", 1, 20), ("SHARPNESS", 1, 15)],
        [("EMAIL_MISMATCH",), ("VALIDITY_UNVERIFIABLE",)],
        [
            (
                other,
                NOON.replace(day=10),
                "ana@example.com",
                "ANA QUISPE",
                "41326541",
                100,
                "VERIFIED",
                0,
            )
        ],
    ]


def test_the_detail_shows_what_was_read_in_that_attempt(db: Connection) -> None:
    public_id, _ = register(db, full_name="ANA QUISPE", birth_date=None)
    register(db, full_name="ANA QUISPE ROJAS")  # verified: it replaces the customer's data

    [[attempt], *_] = detail(db, public_id)

    assert rows(db, "SELECT full_name FROM customer") == [("ANA QUISPE ROJAS",)]
    assert (attempt[3], attempt[6]) == ("ANA QUISPE", None)


def test_an_unknown_attempt_has_four_empty_result_sets(db: Connection) -> None:
    public_id, _ = register(db)

    assert detail(db, UNKNOWN_ID) == [[], [], [], []]
    assert detail(db, public_id[:-1]) == [[], [], [], []]


def test_the_other_attempts_are_the_customer_s_newest_first(db: Connection) -> None:
    # Same email, but other customers: one recorded before and one after.
    register(db, dni=OTHER_DNI)
    oldest = register_at(db, NOON.replace(day=10))
    selected = register_at(db, NOON.replace(day=15))
    same_time = [register_at(db, NOON) for _ in range(2)]
    register(db, dni="76543210")

    [*_, others] = detail(db, selected)

    assert [row[0] for row in others] == [same_time[1], same_time[0], oldest]


# --- Migration --------------------------------------------------------------------------------


def test_the_downgrade_only_drops_the_read_procedures(db: Connection, migrated: Config) -> None:
    public_id, _ = register(db)

    command.downgrade(migrated, "0002")
    try:
        with pytest.raises(pymysql.err.OperationalError, match=r"^\(1305,"):
            list_attempts(db)
        with pytest.raises(pymysql.err.OperationalError, match=r"^\(1305,"):
            detail(db, public_id)
        register(db)
    finally:
        command.upgrade(migrated, "head")

    assert list_attempts(db)[1] == 2
