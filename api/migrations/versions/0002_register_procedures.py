"""Stored procedures for recording attempts (T-12).

Technical design 5.3 and ADR-07. The procedures only persist and query: every rule lives in
`app/onboarding/domain` (RNF-18). `sp_register_attempt` is atomic: checks and flags arrive as JSON
arrays (MySQL has no table-valued parameters), are unpacked with `JSON_TABLE`, and any error rolls
the whole attempt back and is re-raised to the application (RF-REG-04, RF-REG-08).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A routine keeps the sql_mode it was created with. Strict mode turns a bad enum value or a
# truncated string into an error (and a rollback) instead of a warning, whatever the server default.
_STRICT_SQL_MODE = (
    "SET SESSION sql_mode = 'STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
    "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION,ONLY_FULL_GROUP_BY'"
)

_GET_CUSTOMER_EMAILS = """
CREATE PROCEDURE sp_get_customer_emails(IN p_dni CHAR(8))
    READS SQL DATA
    COMMENT 'RF-VER-08: distinct emails of the previous attempts of a DNI'
BEGIN
    SELECT DISTINCT a.email
    FROM verification_attempt AS a
    JOIN customer AS c ON c.id = a.customer_id
    WHERE c.dni = p_dni
    ORDER BY a.email;
END
"""

_REGISTER_ATTEMPT = """
CREATE PROCEDURE sp_register_attempt(
    IN  p_dni            CHAR(8),
    IN  p_full_name      VARCHAR(150),
    IN  p_birth_date     DATE,
    IN  p_email          VARCHAR(254),
    IN  p_check_digit    CHAR(1),
    IN  p_expiry_date    DATE,
    IN  p_sharpness      DECIMAL(10, 2),
    IN  p_score          TINYINT UNSIGNED,
    IN  p_status         VARCHAR(20),
    IN  p_reason_code    VARCHAR(40),
    IN  p_checks         JSON,
    IN  p_flags          JSON,
    OUT p_public_id      CHAR(36),
    OUT p_created_at     DATETIME(3)
)
    MODIFIES SQL DATA
    COMMENT 'RF-REG-01..05: records one attempt with its checks and flags, all or nothing'
BEGIN
    DECLARE v_customer_id BIGINT UNSIGNED;
    DECLARE v_attempt_id BIGINT UNSIGNED;
    DECLARE v_now DATETIME(3) DEFAULT UTC_TIMESTAMP(3);
    DECLARE v_public_id CHAR(36) DEFAULT UUID();
    DECLARE v_state CHAR(5);
    DECLARE v_errno INT;
    DECLARE v_message TEXT;

    -- SQLWARNING too: in strict mode "Data truncated" (1265, e.g. an unknown enum value) is raised
    -- as an error but keeps SQLSTATE 01000, a warning class that SQLEXCEPTION does not catch. It
    -- would leave the transaction open, and the next START TRANSACTION would commit it.
    DECLARE EXIT HANDLER FOR SQLEXCEPTION, SQLWARNING
    BEGIN
        GET DIAGNOSTICS CONDITION 1
            v_state = RETURNED_SQLSTATE, v_errno = MYSQL_ERRNO, v_message = MESSAGE_TEXT;
        ROLLBACK;
        IF LEFT(v_state, 2) = '01' THEN
            -- Re-raised as an error, so the caller never takes a rolled-back attempt as recorded.
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = v_message, MYSQL_ERRNO = v_errno;
        END IF;
        RESIGNAL;
    END;

    START TRANSACTION;

    -- The customer row keeps the reading I trust most: only a VERIFIED attempt overwrites it.
    INSERT INTO customer (dni, full_name, birth_date, created_at, updated_at)
    VALUES (p_dni, p_full_name, p_birth_date, v_now, v_now)
    ON DUPLICATE KEY UPDATE
        id         = LAST_INSERT_ID(id),
        full_name  = IF(p_status = 'VERIFIED', p_full_name, full_name),
        birth_date = IF(p_status = 'VERIFIED', p_birth_date, birth_date),
        updated_at = IF(p_status = 'VERIFIED', v_now, updated_at);
    SET v_customer_id = LAST_INSERT_ID();

    INSERT INTO verification_attempt (
        public_id, customer_id, email, extracted_full_name, extracted_dni,
        extracted_check_digit, extracted_birth_date, extracted_expiry_date,
        sharpness, score, status, reason_code, flag_count, created_at
    ) VALUES (
        v_public_id, v_customer_id, p_email, p_full_name, p_dni,
        p_check_digit, p_birth_date, p_expiry_date,
        p_sharpness, p_score, p_status, p_reason_code, JSON_LENGTH(p_flags), v_now
    );
    SET v_attempt_id = LAST_INSERT_ID();

    INSERT INTO attempt_check (attempt_id, check_type, passed, points)
    SELECT v_attempt_id, j.check_type, j.passed, j.points
    FROM JSON_TABLE(p_checks, '$[*]' COLUMNS (
        check_type VARCHAR(20)      PATH '$.type'   ERROR ON EMPTY ERROR ON ERROR,
        passed     TINYINT          PATH '$.passed' ERROR ON EMPTY ERROR ON ERROR,
        points     TINYINT UNSIGNED PATH '$.points' ERROR ON EMPTY ERROR ON ERROR
    )) AS j;

    INSERT INTO attempt_flag (attempt_id, flag_type)
    SELECT v_attempt_id, j.flag_type
    FROM JSON_TABLE(p_flags, '$[*]' COLUMNS (
        flag_type VARCHAR(30) PATH '$' ERROR ON EMPTY ERROR ON ERROR
    )) AS j;

    COMMIT;

    SET p_public_id = v_public_id;
    SET p_created_at = v_now;
END
"""


def upgrade() -> None:
    op.execute(_STRICT_SQL_MODE)
    op.execute(_GET_CUSTOMER_EMAILS)
    op.execute(_REGISTER_ATTEMPT)


def downgrade() -> None:
    op.execute("DROP PROCEDURE IF EXISTS sp_register_attempt")
    op.execute("DROP PROCEDURE IF EXISTS sp_get_customer_emails")
