"""Stored procedures for the operator view (T-21).

Technical design 5.3 (RF-OPE-01 to RF-OPE-08). They only read, and hold no rules.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-30
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A routine keeps the sql_mode it was created with (see 0002).
_STRICT_SQL_MODE = (
    "SET SESSION sql_mode = 'STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
    "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION,ONLY_FULL_GROUP_BY'"
)

_SUMMARY_COLUMNS = """
        a.public_id, a.created_at, a.email, a.extracted_full_name, a.extracted_dni,
        a.score, a.status, a.flag_count"""

# A DNI never equals an email, so one parameter is enough for both searches. `v_customer_id` is
# the customer with that DNI. If there is one, emails are not compared: with a plain OR of both
# columns, MySQL 8.4 reads the whole table. The collation of the email column ignores accents: the
# first comparison can use its index, the second one is exact.
_FILTERS = """
    WHERE (p_status IS NULL OR a.status = p_status)
      AND (
          p_search IS NULL
          OR a.customer_id = v_customer_id
          OR (
              v_customer_id IS NULL
              AND a.email = p_search
              AND a.email COLLATE utf8mb4_0900_as_cs = p_search
          )
      )"""

_LIST_ATTEMPTS = f"""
CREATE PROCEDURE sp_list_attempts(
    IN p_status VARCHAR(20),
    IN p_search VARCHAR(254),
    IN p_limit  INT UNSIGNED,
    IN p_offset INT UNSIGNED
)
    READS SQL DATA
    COMMENT 'RF-OPE-01..05: one page of attempts, newest first, and the total; NULL = no filter'
BEGIN
    DECLARE v_customer_id BIGINT UNSIGNED;

    SET v_customer_id = (SELECT c.id FROM customer AS c WHERE c.dni = p_search);

    SELECT {_SUMMARY_COLUMNS}
    FROM verification_attempt AS a
    {_FILTERS}
    ORDER BY a.created_at DESC, a.id DESC
    LIMIT p_limit OFFSET p_offset;

    SELECT COUNT(*)
    FROM verification_attempt AS a
    {_FILTERS};
END
"""  # noqa: S608 - fixed SQL fragments, no input

_GET_ATTEMPT_DETAIL = f"""
CREATE PROCEDURE sp_get_attempt_detail(IN p_public_id CHAR(36))
    READS SQL DATA
    COMMENT 'RF-OPE-06..07: attempt, checks, flags and other attempts; all empty if unknown'
BEGIN
    DECLARE v_attempt_id BIGINT UNSIGNED;
    DECLARE v_customer_id BIGINT UNSIGNED;

    -- As scalar subqueries, an unknown ID gives NULL instead of a "no data" warning.
    SET v_attempt_id = (SELECT id FROM verification_attempt WHERE public_id = p_public_id);
    SET v_customer_id = (SELECT customer_id FROM verification_attempt WHERE id = v_attempt_id);

    SELECT
        a.public_id, a.created_at, a.email, a.extracted_full_name, a.extracted_dni,
        a.extracted_check_digit, a.extracted_birth_date, a.extracted_expiry_date,
        a.score, a.status, a.reason_code
    FROM verification_attempt AS a
    WHERE a.id = v_attempt_id;

    -- Enums are sorted by their position, which is the order of the domain.
    SELECT k.check_type, k.passed, k.points
    FROM attempt_check AS k
    WHERE k.attempt_id = v_attempt_id
    ORDER BY k.check_type;

    SELECT f.flag_type
    FROM attempt_flag AS f
    WHERE f.attempt_id = v_attempt_id
    ORDER BY f.flag_type;

    SELECT {_SUMMARY_COLUMNS}
    FROM verification_attempt AS a
    WHERE a.customer_id = v_customer_id AND a.id <> v_attempt_id
    ORDER BY a.created_at DESC, a.id DESC;
END
"""  # noqa: S608 - fixed SQL fragments, no input


def upgrade() -> None:
    op.execute(_STRICT_SQL_MODE)
    op.execute(_LIST_ATTEMPTS)
    op.execute(_GET_ATTEMPT_DETAIL)


def downgrade() -> None:
    op.execute("DROP PROCEDURE IF EXISTS sp_get_attempt_detail")
    op.execute("DROP PROCEDURE IF EXISTS sp_list_attempts")
