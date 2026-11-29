"""T-11: tables, constraints and indexes from technical design 5.1 and 5.2."""

from typing import cast

import pymysql
import pytest
from alembic import command
from alembic.config import Config
from pymysql.connections import Connection

pytestmark = pytest.mark.integration


def query(db: Connection, sql: str, *args: object) -> list[tuple[object, ...]]:
    with db.cursor() as cursor:
        cursor.execute(sql, args)
        return list(cursor.fetchall())


def insert_customer(db: Connection, dni: str = "41326541") -> int:
    with db.cursor() as cursor:
        cursor.execute("INSERT INTO customer (dni, full_name) VALUES (%s, 'ANA QUISPE')", (dni,))
        return cursor.lastrowid


def insert_attempt(db: Connection, customer_id: int, **overrides: object) -> int:
    values: dict[str, object] = {
        "public_id": "00000000-0000-0000-0000-000000000001",
        "customer_id": customer_id,
        "email": "ana@example.com",
        "extracted_full_name": "ANA QUISPE",
        "extracted_dni": "41326541",
        "sharpness": 781.0,
        "score": 100,
        "status": "VERIFIED",
        "reason_code": "MEETS_VERIFICATION",
    } | overrides
    columns = ", ".join(values)
    placeholders = ", ".join(["%s"] * len(values))
    with db.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO verification_attempt ({columns}) VALUES ({placeholders})",  # noqa: S608
            tuple(values.values()),
        )
        return cursor.lastrowid


def test_creates_the_four_tables(db: Connection) -> None:
    rows = query(
        db,
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_name <> 'alembic_version' ORDER BY table_name",
    )

    assert [row[0] for row in rows] == [
        "attempt_check",
        "attempt_flag",
        "customer",
        "verification_attempt",
    ]


def test_tables_use_utf8mb4_and_innodb(db: Connection) -> None:
    rows = query(
        db,
        "SELECT DISTINCT engine, table_collation FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_name <> 'alembic_version'",
    )

    assert rows == [("InnoDB", "utf8mb4_0900_ai_ci")]


def test_customer_dni_is_unique(db: Connection) -> None:
    insert_customer(db)

    with pytest.raises(pymysql.err.IntegrityError):
        insert_customer(db)


@pytest.mark.parametrize("dni", ["1234567", "1234567a", "12 45678"])
def test_customer_dni_must_be_eight_digits(db: Connection, dni: str) -> None:
    with pytest.raises(pymysql.err.OperationalError, match="3819"):  # check constraint violated
        insert_customer(db, dni)


def test_timestamps_default_to_utc_with_milliseconds(db: Connection) -> None:
    customer_id = insert_customer(db)

    [(created_at, updated_at, drift)] = query(
        db,
        "SELECT created_at, updated_at, "
        "ABS(TIMESTAMPDIFF(SECOND, created_at, UTC_TIMESTAMP())) FROM customer WHERE id = %s",
        customer_id,
    )

    assert created_at == updated_at
    assert isinstance(drift, int)
    assert drift < 5


def test_an_attempt_needs_an_existing_customer(db: Connection) -> None:
    with pytest.raises(pymysql.err.IntegrityError):
        insert_attempt(db, customer_id=999_999)


def test_a_customer_with_attempts_cannot_be_deleted(db: Connection) -> None:
    insert_attempt(db, insert_customer(db))

    with pytest.raises(pymysql.err.IntegrityError):
        query(db, "DELETE FROM customer")


@pytest.mark.parametrize(
    "overrides",
    [
        {"score": 101},
        {"sharpness": -1},
        {"status": "APPROVED"},
        {"extracted_dni": "1234567a"},
        {"extracted_check_digit": "x"},
    ],
)
def test_attempt_rejects_values_out_of_its_domain(
    db: Connection, overrides: dict[str, object]
) -> None:
    customer_id = insert_customer(db)

    with pytest.raises((pymysql.err.OperationalError, pymysql.err.DataError)):
        insert_attempt(db, customer_id, **overrides)


def test_attempt_public_id_is_unique(db: Connection) -> None:
    customer_id = insert_customer(db)
    insert_attempt(db, customer_id)

    with pytest.raises(pymysql.err.IntegrityError):
        insert_attempt(db, customer_id)


def test_a_failed_check_cannot_award_points(db: Connection) -> None:
    attempt_id = insert_attempt(db, insert_customer(db))

    with pytest.raises(pymysql.err.OperationalError, match="3819"):
        query(
            db,
            "INSERT INTO attempt_check (attempt_id, check_type, passed, points) "
            "VALUES (%s, 'FACE', 0, 20)",
            attempt_id,
        )


def test_checks_and_flags_are_not_duplicated_per_attempt(db: Connection) -> None:
    attempt_id = insert_attempt(db, insert_customer(db))
    query(db, "INSERT INTO attempt_flag VALUES (%s, 'EMAIL_MISMATCH')", attempt_id)

    with pytest.raises(pymysql.err.IntegrityError):
        query(db, "INSERT INTO attempt_flag VALUES (%s, 'EMAIL_MISMATCH')", attempt_id)


def test_indexes_support_the_operator_queries(db: Connection) -> None:
    rows = query(
        db,
        "SELECT index_name, GROUP_CONCAT(CONCAT(column_name, ' ', collation) "
        "ORDER BY seq_in_index SEPARATOR ', ') FROM information_schema.statistics "
        "WHERE table_schema = DATABASE() AND table_name = 'verification_attempt' "
        "GROUP BY index_name",
    )

    assert dict(cast("list[tuple[str, str]]", rows)) == {
        "PRIMARY": "id A",
        "uq_attempt_public_id": "public_id A",
        "ix_attempt_created": "created_at D, id D",
        "ix_attempt_status_created": "status A, created_at D",
        "ix_attempt_customer_created": "customer_id A, created_at D",  # also serves the FK
        "ix_attempt_email": "email A",
    }


def test_migrations_downgrade_and_upgrade_cleanly(migrated: Config, db: Connection) -> None:
    command.downgrade(migrated, "base")
    assert query(db, "SHOW TABLES LIKE 'customer'") == []

    command.upgrade(migrated, "head")
    assert query(db, "SHOW TABLES LIKE 'customer'") == [("customer",)]
