"""Schema: customer, verification_attempt, attempt_check and attempt_flag (T-11).

Technical design 5.1 (entities) and 5.2 (constraints and indexes). Raw SQL on purpose: the
database is reached through stored procedures, so there is no ORM model to autogenerate from.
Timestamps are UTC with milliseconds; MySQL DDL commits implicitly, so each statement stands alone.

Revision ID: 0001
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE_OPTIONS = "ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COLLATE = utf8mb4_0900_ai_ci"

_CREATE_CUSTOMER = f"""
CREATE TABLE customer (
    id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    dni         CHAR(8)         NOT NULL,
    full_name   VARCHAR(150)    NOT NULL,
    birth_date  DATE            NULL,
    created_at  DATETIME(3)     NOT NULL DEFAULT (UTC_TIMESTAMP(3)),
    updated_at  DATETIME(3)     NOT NULL DEFAULT (UTC_TIMESTAMP(3)),
    CONSTRAINT pk_customer PRIMARY KEY (id),
    CONSTRAINT uq_customer_dni UNIQUE (dni),
    CONSTRAINT ck_customer_dni CHECK (REGEXP_LIKE(dni, '^[0-9]{{8}}$', 'c'))
) {_TABLE_OPTIONS}
"""

_CREATE_ATTEMPT = f"""
CREATE TABLE verification_attempt (
    id                     BIGINT UNSIGNED  NOT NULL AUTO_INCREMENT,
    public_id              CHAR(36)         NOT NULL,
    customer_id            BIGINT UNSIGNED  NOT NULL,
    email                  VARCHAR(254)     NOT NULL,
    extracted_full_name    VARCHAR(150)     NOT NULL,
    extracted_dni          CHAR(8)          NOT NULL,
    extracted_check_digit  CHAR(1)          NULL,
    extracted_birth_date   DATE             NULL,
    extracted_expiry_date  DATE             NULL,
    sharpness              DECIMAL(10, 2)   NOT NULL,
    score                  TINYINT UNSIGNED NOT NULL,
    status                 ENUM('VERIFIED', 'IN_REVIEW', 'REJECTED') NOT NULL,
    reason_code            VARCHAR(40)      NOT NULL,
    flag_count             TINYINT UNSIGNED NOT NULL DEFAULT 0,
    created_at             DATETIME(3)      NOT NULL DEFAULT (UTC_TIMESTAMP(3)),
    CONSTRAINT pk_verification_attempt PRIMARY KEY (id),
    CONSTRAINT uq_attempt_public_id UNIQUE (public_id),
    CONSTRAINT fk_attempt_customer FOREIGN KEY (customer_id)
        REFERENCES customer (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT ck_attempt_score CHECK (score BETWEEN 0 AND 100),
    CONSTRAINT ck_attempt_sharpness CHECK (sharpness >= 0),
    CONSTRAINT ck_attempt_dni CHECK (REGEXP_LIKE(extracted_dni, '^[0-9]{{8}}$', 'c')),
    CONSTRAINT ck_attempt_check_digit CHECK (
        extracted_check_digit IS NULL OR REGEXP_LIKE(extracted_check_digit, '^[0-9]$', 'c')
    ),
    INDEX ix_attempt_created (created_at DESC, id DESC),
    INDEX ix_attempt_status_created (status, created_at DESC),
    INDEX ix_attempt_customer_created (customer_id, created_at DESC),
    INDEX ix_attempt_email (email)
) {_TABLE_OPTIONS}
"""

_CREATE_CHECK = f"""
CREATE TABLE attempt_check (
    attempt_id  BIGINT UNSIGNED  NOT NULL,
    check_type  ENUM('CHECK_DIGIT', 'NAME', 'FACE', 'SHARPNESS') NOT NULL,
    passed      BOOLEAN          NOT NULL,
    points      TINYINT UNSIGNED NOT NULL,
    CONSTRAINT pk_attempt_check PRIMARY KEY (attempt_id, check_type),
    CONSTRAINT fk_check_attempt FOREIGN KEY (attempt_id)
        REFERENCES verification_attempt (id) ON DELETE RESTRICT ON UPDATE RESTRICT,
    CONSTRAINT ck_check_points CHECK (points <= 100 AND (passed OR points = 0))
) {_TABLE_OPTIONS}
"""

_CREATE_FLAG = f"""
CREATE TABLE attempt_flag (
    attempt_id  BIGINT UNSIGNED NOT NULL,
    flag_type   ENUM(
        'EMAIL_MISMATCH', 'CHECK_DIGIT_MISMATCH', 'DOCUMENT_EXPIRED',
        'AGE_UNVERIFIABLE', 'VALIDITY_UNVERIFIABLE'
    ) NOT NULL,
    CONSTRAINT pk_attempt_flag PRIMARY KEY (attempt_id, flag_type),
    CONSTRAINT fk_flag_attempt FOREIGN KEY (attempt_id)
        REFERENCES verification_attempt (id) ON DELETE RESTRICT ON UPDATE RESTRICT
) {_TABLE_OPTIONS}
"""


def upgrade() -> None:
    for statement in (_CREATE_CUSTOMER, _CREATE_ATTEMPT, _CREATE_CHECK, _CREATE_FLAG):
        op.execute(statement)


def downgrade() -> None:
    for table in ("attempt_flag", "attempt_check", "verification_attempt", "customer"):
        op.execute(f"DROP TABLE {table}")
