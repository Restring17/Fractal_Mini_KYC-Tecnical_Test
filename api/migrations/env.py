"""Alembic environment.

Migrations are raw SQL (`op.execute`), so there is no ORM metadata. The connection URL is
built from the same settings as the API (`MYSQL_*` variables), never from `alembic.ini`.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, create_engine, pool

from app.shared.config import get_settings

if context.config.config_file_name is not None:
    # The default would silence the application's loggers when the tests run the migrations.
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def _database_url() -> URL:
    s = get_settings()
    return URL.create(
        "mysql+pymysql",
        username=s.mysql_user,
        password=s.mysql_password.get_secret_value(),
        host=s.mysql_host,
        port=s.mysql_port,
        database=s.mysql_database,
        query={"charset": "utf8mb4"},
    )


def run_migrations_offline() -> None:
    """Emit the SQL to stdout (`alembic upgrade head --sql`) without a connection."""
    context.configure(url=_database_url(), literal_binds=True, target_metadata=None)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=None)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
