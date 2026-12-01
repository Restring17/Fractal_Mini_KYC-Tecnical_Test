"""T-28: temporary seed of 1,000 attempts for RNF-03, and its cleanup. Results: README.md.

It only needs PyMySQL and the `MYSQL_*` variables, so it can run in the `api` container, which
reaches the private database but has no `spikes/` folder. It arrives through the standard input:

    python - check                     # Counts only.
    python - seed                      # Stops if there is any marked data.
    python - clean --load N            # Dry run: what it would delete.
    python - clean --load N --confirm  # PERMANENT. N: the submissions recorded by the measurement.

It deletes the attempts with the marked emails, and their customers if they have no others. All
the data is made up. It never prints credentials, emails or DNIs.
"""

import argparse
import json
import os
import sys
from typing import Any

import pymysql

ATTEMPTS = 1000
CUSTOMERS = 500
FIRST_DNI = 99_000_001
LOAD_EMAIL = "t28-load@example.com"

IS_SEED = "REGEXP_LIKE(a.email, '^t28-seed-[0-9]{4}@example[.]com$', 'c')"
IS_LOAD = f"a.email = '{LOAD_EMAIL}' COLLATE utf8mb4_0900_as_cs"
IS_RESERVED = f"c.dni BETWEEN '{FIRST_DNI}' AND '{FIRST_DNI + CUSTOMERS - 1}'"
JOINED = "FROM verification_attempt AS a JOIN customer AS c ON c.id = a.customer_id"

COUNTS = {
    "attempts": "SELECT COUNT(*) FROM verification_attempt",
    "customers": "SELECT COUNT(*) FROM customer",
    "seed attempts": f"SELECT COUNT(*) FROM verification_attempt AS a WHERE {IS_SEED}",
    "customers with a reserved DNI": f"SELECT COUNT(*) FROM customer AS c WHERE {IS_RESERVED}",
    "load attempts": f"SELECT COUNT(*) FROM verification_attempt AS a WHERE {IS_LOAD}",
}
# Two more ways to count the seed. All of them must agree before deleting it.
CLEANUP_COUNTS = COUNTS | {
    "seed attempts with their DNI": (
        f"SELECT COUNT(*) {JOINED} WHERE {IS_SEED} AND {IS_RESERVED} AND a.extracted_dni = c.dni"
    ),
    "attempts of customers with a reserved DNI": f"SELECT COUNT(*) {JOINED} WHERE {IS_RESERVED}",
}

CHECK_POINTS = {"CHECK_DIGIT": 35, "NAME": 30, "FACE": 20, "SHARPNESS": 15}
# Status, reason, failed checks and flags: consistent with the score and thresholds of the app.
VERIFIED = ("VERIFIED", "MEETS_VERIFICATION", set[str](), list[str]())
IN_REVIEW = ("IN_REVIEW", "FLAGGED", {"CHECK_DIGIT"}, ["CHECK_DIGIT_MISMATCH"])
REJECTED = ("REJECTED", "LOW_SCORE", {"NAME", "FACE"}, list[str]())
OUTCOMES = [VERIFIED] * 15 + [IN_REVIEW] * 4 + [REJECTED]


class StopError(Exception):
    """A check failed, so the script must not continue."""


def connect() -> Any:
    return pymysql.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ["MYSQL_PORT"]),
        database=os.environ["MYSQL_DATABASE"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        charset="utf8mb4",
        connect_timeout=10,
        autocommit=True,
    )


def count(cursor: Any, queries: dict[str, str]) -> dict[str, int]:
    counts = {}
    for name, sql in queries.items():
        cursor.execute(sql)
        counts[name] = cursor.fetchone()[0]
    return counts


def show(title: str, counts: dict[str, int]) -> None:
    print(title)
    for name, value in counts.items():
        print(f"{name}: {value}")


def seed(cursor: Any) -> None:
    before = count(cursor, COUNTS)
    show("Before", before)
    if any(before[n] for n in before if n not in ("attempts", "customers")):
        raise StopError("There is marked data already. Nothing was written.")

    for number in range(1, ATTEMPTS + 1):
        try:
            register(cursor, number)
        except pymysql.err.Error as error:
            # Each attempt has its own transaction.
            raise StopError(
                f"Attempt {number} failed (MySQL error {error.args[0]}): the seed is incomplete."
                " Run `check` before anything else."
            ) from None

    after = count(cursor, COUNTS)
    show("After", after)
    if after["seed attempts"] != ATTEMPTS:
        raise StopError("The seed does not have the expected number of attempts.")


def register(cursor: Any, number: int) -> None:
    customer = (number - 1) % CUSTOMERS
    status, reason, failed, flags = OUTCOMES[number % len(OUTCOMES)]
    checks = [
        {"type": name, "passed": int(name not in failed), "points": points * (name not in failed)}
        for name, points in CHECK_POINTS.items()
    ]
    cursor.execute(
        "CALL sp_register_attempt(%s, %s, '1990-01-01', %s, '0', '2035-01-01', 400, %s, %s, %s,"
        " %s, %s, @public_id, @created_at)",
        (
            str(FIRST_DNI + customer),
            "CLIENTE FICTICIO DE PRUEBA",
            f"t28-seed-{number:04d}@example.com",
            sum(check["points"] for check in checks),
            status,
            reason,
            json.dumps(checks),
            json.dumps(flags),
        ),
    )


def clean(connection: Any, cursor: Any, load: int, confirm: bool) -> None:
    connection.begin()
    try:
        # Locked until the end, so what is counted is what is deleted.
        cursor.execute(
            "SELECT a.id, a.customer_id FROM verification_attempt AS a"
            f" WHERE {IS_SEED} OR {IS_LOAD} FOR UPDATE"
        )
        marked = cursor.fetchall()
        before = count(cursor, CLEANUP_COUNTS)
        show("Before", before)
        expected = {
            "seed attempts": ATTEMPTS,
            "seed attempts with their DNI": ATTEMPTS,
            "attempts of customers with a reserved DNI": ATTEMPTS,
            "customers with a reserved DNI": CUSTOMERS,
            "load attempts": load,
        }
        wrong = [name for name, value in expected.items() if before[name] != value]
        if wrong or len(marked) != ATTEMPTS + load:
            raise StopError(f"Unexpected counts ({', '.join(wrong) or 'marked attempts'}).")

        deleted = delete(cursor, marked)
        after = count(cursor, COUNTS)
        if (
            deleted["attempts"] != ATTEMPTS + load
            or after["attempts"] != before["attempts"] - deleted["attempts"]
            or after["customers"] != before["customers"] - deleted["customers"]
            or any(after[n] for n in after if n not in ("attempts", "customers"))
        ):
            raise StopError("The result is not the expected one.")
        show("Deleted" if confirm else "Would be deleted", deleted)
        show("After", after)
    except BaseException:
        connection.rollback()
        raise
    if confirm:
        connection.commit()
        print("Committed.")
    else:
        connection.rollback()
        print("Dry run: everything was undone. Nothing was deleted.")


def delete(cursor: Any, marked: Any) -> dict[str, int]:
    attempts = [attempt for attempt, _ in marked]
    customers = sorted({customer for _, customer in marked})
    in_attempts = ", ".join(["%s"] * len(attempts))
    in_customers = ", ".join(["%s"] * len(customers))
    return {
        "flags": cursor.execute(
            f"DELETE FROM attempt_flag WHERE attempt_id IN ({in_attempts})", attempts
        ),
        "checks": cursor.execute(
            f"DELETE FROM attempt_check WHERE attempt_id IN ({in_attempts})", attempts
        ),
        "attempts": cursor.execute(
            f"DELETE FROM verification_attempt WHERE id IN ({in_attempts})", attempts
        ),
        # Every customer has an attempt, so one without any was created by the marked ones.
        "customers": cursor.execute(
            f"DELETE FROM customer WHERE id IN ({in_customers}) AND NOT EXISTS"
            " (SELECT 1 FROM verification_attempt AS a WHERE a.customer_id = customer.id)",
            customers,
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="performance_seed")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("seed")
    cleanup = commands.add_parser("clean")
    cleanup.add_argument("--load", type=int, required=True)
    cleanup.add_argument("--confirm", action="store_true")
    args = parser.parse_args()

    try:
        connection = connect()
    except KeyError as error:
        sys.exit(f"Missing variable: {error.args[0]}")
    except pymysql.err.Error as error:
        # The message can have the host and the user.
        sys.exit(f"Could not connect (MySQL error {error.args[0]}).")

    try:
        with connection.cursor() as cursor:
            if args.command == "check":
                show("Now", count(cursor, COUNTS))
            elif args.command == "seed":
                seed(cursor)
            else:
                clean(connection, cursor, args.load, args.confirm)
    except StopError as error:
        suffix = " Nothing was deleted." if args.command == "clean" else ""
        sys.exit(f"{error}{suffix}")
    except pymysql.err.Error as error:
        suffix = (
            " Nothing was deleted, unless the error happened while committing: run `check`."
            if args.command == "clean"
            else " Run `check`."
        )
        sys.exit(f"MySQL error {error.args[0]}.{suffix}")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
