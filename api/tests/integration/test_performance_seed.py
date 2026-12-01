"""The T-28 seed and its cleanup, which deletes rows from the deployed database.

The script arrives through the standard input, as in the Railway container, which has no
`spikes/` folder.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from pymysql.connections import Connection

pytestmark = pytest.mark.integration

SCRIPT = Path(__file__).resolve().parents[2] / "spikes" / "performance_seed.py"
LOAD_EMAIL = "t28-load@example.com"
SPECIMEN_DNI = "41326541"
type Rows = tuple[tuple[object, ...], ...]


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the script outside the project folder, with the variables of the `migrated` fixture."""
    return subprocess.run(  # noqa: S603 - fixed command
        [sys.executable, "-", *args],
        input=SCRIPT.read_text(encoding="utf-8"),
        capture_output=True,
        text=True,
        cwd="/",
        env=dict(os.environ),
        timeout=120,
        check=False,
    )


def query(db: Connection, sql: str) -> Rows:
    with db.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


def snapshot(db: Connection) -> list[Rows]:
    return [
        query(db, "SELECT * FROM customer ORDER BY id"),
        query(db, "SELECT * FROM verification_attempt ORDER BY id"),
        query(db, "SELECT * FROM attempt_check ORDER BY attempt_id, check_type"),
        query(db, "SELECT * FROM attempt_flag ORDER BY attempt_id, flag_type"),
    ]


def register(db: Connection, email: str, dni: str = SPECIMEN_DNI) -> None:
    with db.cursor() as cursor:
        cursor.execute(
            "CALL sp_register_attempt(%s, 'ANA PEREZ', '1990-01-01', %s, '5', '2030-01-01', 400,"
            " 100, 'IN_REVIEW', 'FLAGGED', %s, %s, @id, @at)",
            (dni, email, '[{"type": "FACE", "passed": 1, "points": 20}]', '["EMAIL_MISMATCH"]'),
        )


def test_seed_records_complete_attempts(db: Connection) -> None:
    register(db, "someone@example.com")

    result = run("seed")

    assert result.returncode == 0, result.stderr
    assert query(db, "SELECT COUNT(*), COUNT(DISTINCT customer_id) FROM verification_attempt") == (
        (1001, 501),
    )
    seeded = "email LIKE 't28-seed-%@example.com'"
    assert query(
        db,
        "SELECT COUNT(DISTINCT email), MIN(email), MAX(email), MIN(extracted_dni),"  # noqa: S608
        f" MAX(extracted_dni) FROM verification_attempt WHERE {seeded}",
    ) == ((1000, "t28-seed-0001@example.com", "t28-seed-1000@example.com", "99000001", "99000500"),)
    assert query(
        db,
        f"SELECT COUNT(DISTINCT status) FROM verification_attempt WHERE {seeded}",  # noqa: S608
    ) == ((3,),)
    # The score is the sum of the points and `flag_count` matches the flags, as in the app.
    assert query(
        db,
        "SELECT COUNT(*) FROM verification_attempt AS a"  # noqa: S608
        f" WHERE {seeded} AND (a.score <>"
        " (SELECT SUM(k.points) FROM attempt_check AS k WHERE k.attempt_id = a.id)"
        " OR (SELECT COUNT(*) FROM attempt_check AS k WHERE k.attempt_id = a.id) <> 4"
        " OR a.flag_count <>"
        " (SELECT COUNT(*) FROM attempt_flag AS f WHERE f.attempt_id = a.id))",
    ) == ((0,),)


@pytest.mark.parametrize(
    ("email", "dni"),
    [
        ("t28-seed-0001@example.com", SPECIMEN_DNI),
        ("someone@example.com", "99000500"),
        (LOAD_EMAIL, SPECIMEN_DNI),
    ],
    ids=["seed email", "reserved DNI", "load email"],
)
def test_seed_writes_nothing_if_there_is_marked_data(db: Connection, email: str, dni: str) -> None:
    register(db, email, dni)
    before = snapshot(db)

    result = run("seed")

    assert result.returncode == 1
    assert "Nothing was written" in result.stderr
    assert snapshot(db) == before


def test_clean_restores_the_other_data(db: Connection) -> None:
    register(db, "someone@example.com")
    # Emails that only look like the marked ones.
    register(db, "t28-seed-1@example.com", "12345678")
    register(db, "t28-seed-0001@example.com.pe", "12345678")
    register(db, "x-t28-load@example.com", "12345678")
    before = snapshot(db)
    assert run("seed").returncode == 0
    register(db, LOAD_EMAIL)
    register(db, LOAD_EMAIL, "87654321")  # Its customer did not exist.

    result = run("clean", "--load", "2", "--confirm")

    assert result.returncode == 0, result.stderr
    assert snapshot(db) == before


def test_clean_without_confirmation_deletes_nothing(db: Connection) -> None:
    assert run("seed").returncode == 0
    register(db, LOAD_EMAIL)
    before = snapshot(db)

    result = run("clean", "--load", "1")

    assert result.returncode == 0, result.stderr
    assert "Dry run" in result.stdout
    assert snapshot(db) == before


@pytest.mark.parametrize("load", ["0", "2"])
def test_clean_deletes_nothing_if_the_submissions_do_not_match(db: Connection, load: str) -> None:
    assert run("seed").returncode == 0
    register(db, LOAD_EMAIL)
    before = snapshot(db)

    result = run("clean", "--load", load, "--confirm")

    assert result.returncode == 1
    assert "Nothing was deleted" in result.stderr
    assert snapshot(db) == before


def test_clean_deletes_nothing_if_the_seed_is_incomplete(db: Connection) -> None:
    register(db, "t28-seed-0001@example.com", "99000001")
    before = snapshot(db)

    result = run("clean", "--load", "0", "--confirm")

    assert result.returncode == 1
    assert "Nothing was deleted" in result.stderr
    assert snapshot(db) == before


def test_clean_deletes_nothing_if_a_seed_email_has_another_dni(db: Connection) -> None:
    assert run("seed").returncode == 0
    with db.cursor() as cursor:
        cursor.execute(
            "UPDATE verification_attempt SET extracted_dni = %s"
            " WHERE email = 't28-seed-0001@example.com'",
            (SPECIMEN_DNI,),
        )
    before = snapshot(db)

    result = run("clean", "--load", "0", "--confirm")

    assert result.returncode == 1
    assert snapshot(db) == before


def test_a_failure_halfway_undoes_the_whole_cleanup(db: Connection) -> None:
    assert run("seed").returncode == 0
    before = snapshot(db)
    with db.cursor() as cursor:
        # Customers are deleted last, and this row stops one of them from being deleted.
        cursor.execute(
            "CREATE TABLE blocker (customer_id BIGINT UNSIGNED,"
            " FOREIGN KEY (customer_id) REFERENCES customer (id))"
        )
        try:
            cursor.execute("INSERT INTO blocker SELECT MAX(id) FROM customer")
            result = run("clean", "--load", "0", "--confirm")
            after = snapshot(db)
        finally:
            cursor.execute("DROP TABLE blocker")

    assert result.returncode == 1
    assert "Nothing was deleted" in result.stderr
    assert after == before


def test_check_only_prints_counts(db: Connection) -> None:
    register(db, LOAD_EMAIL)
    before = snapshot(db)

    result = run("check")

    assert result.returncode == 0, result.stderr
    assert "attempts: 1\ncustomers: 1\nseed attempts: 0\n" in result.stdout
    assert "customers with a reserved DNI: 0\nload attempts: 1\n" in result.stdout
    assert SPECIMEN_DNI not in result.stdout
    assert snapshot(db) == before


def test_a_connection_error_does_not_show_its_details(
    migrated: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MYSQL_PASSWORD", "wrong-password")

    result = run("check")

    assert result.returncode == 1
    assert "Traceback" not in result.stderr
    assert "wrong-password" not in result.stderr
    assert os.environ["MYSQL_HOST"] not in result.stderr
