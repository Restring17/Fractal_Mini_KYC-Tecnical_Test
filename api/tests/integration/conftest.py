"""MySQL 8.4 in a throwaway container, migrated with the real Alembic revisions.

Requires Docker. Skip these tests locally with `pytest -m "not integration"`.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pymysql
import pytest
from alembic import command
from alembic.config import Config
from pymysql.connections import Connection
from testcontainers.community.mysql import MySqlContainer

from app.shared.config import get_settings

MYSQL_IMAGE = "mysql:8.4"  # same image as docker-compose.yml
API_DIR = Path(__file__).resolve().parents[2]
TABLES = ("attempt_flag", "attempt_check", "verification_attempt", "customer")


@pytest.fixture(scope="session")
def mysql() -> Iterator[MySqlContainer]:
    # A non-root user, like the compose and Railway setups: the migrations must not need root.
    container = MySqlContainer(
        MYSQL_IMAGE, username="mini_kyc", password="test-only", dbname="mini_kyc"
    ).with_command("--character-set-server=utf8mb4 --collation-server=utf8mb4_0900_ai_ci")
    with container:
        yield container


@pytest.fixture(scope="session")
def alembic_config(mysql: MySqlContainer) -> Iterator[Config]:
    variables = {
        "MYSQL_HOST": mysql.get_container_host_ip(),
        "MYSQL_PORT": str(mysql.get_exposed_port(3306)),
        "MYSQL_DATABASE": "mini_kyc",
        "MYSQL_USER": "mini_kyc",
        "MYSQL_PASSWORD": "test-only",
    }
    previous = {name: os.environ.get(name) for name in variables}
    os.environ.update(variables)
    get_settings.cache_clear()
    try:
        yield Config(str(API_DIR / "alembic.ini"))
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        get_settings.cache_clear()


@pytest.fixture(scope="session")
def migrated(alembic_config: Config) -> Config:
    command.upgrade(alembic_config, "head")
    return alembic_config


@pytest.fixture
def db(mysql: MySqlContainer, migrated: Config) -> Iterator[Connection]:
    connection = pymysql.connect(
        host=mysql.get_container_host_ip(),
        port=int(mysql.get_exposed_port(3306)),
        user="mini_kyc",
        password="test-only",
        database="mini_kyc",
        charset="utf8mb4",
        autocommit=True,
    )
    try:
        yield connection
    finally:
        with connection.cursor() as cursor:
            for table in TABLES:
                cursor.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names
        connection.close()
