"""MySQL connection pool (aiomysql).

The pool starts empty (`minsize=0`), so the API boots even when MySQL is down and the
health check reports it instead of the process crashing in a restart loop.
"""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import AbstractAsyncContextManager
from typing import Any, Protocol, cast

import aiomysql  # pyright: ignore[reportMissingTypeStubs]
import pymysql
from fastapi import Request

from app.shared.config import Settings


class Cursor(Protocol):
    async def execute(self, query: str, args: tuple[object, ...] | None = None) -> int: ...

    async def fetchall(self) -> Sequence[tuple[object, ...]]: ...

    async def nextset(self) -> bool | None: ...


class Connection(Protocol):
    def cursor(self) -> AbstractAsyncContextManager[Cursor]: ...

    async def ping(self, reconnect: bool = ...) -> None: ...


class Pool(Protocol):
    def acquire(self) -> AbstractAsyncContextManager[Connection]: ...

    def close(self) -> None: ...

    async def wait_closed(self) -> None: ...


PoolFactory = Callable[..., Awaitable[Pool]]


async def _create_aiomysql_pool(**kwargs: Any) -> Pool:
    pool = await aiomysql.create_pool(**kwargs)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    return cast(Pool, pool)


class Database:
    """Owns the connection pool for the lifetime of the application."""

    def __init__(
        self, settings: Settings, pool_factory: PoolFactory = _create_aiomysql_pool
    ) -> None:
        self._settings = settings
        self._pool_factory = pool_factory
        self._pool: Pool | None = None

    async def connect(self) -> None:
        s = self._settings
        self._pool = await self._pool_factory(
            host=s.mysql_host,
            port=s.mysql_port,
            user=s.mysql_user,
            password=s.mysql_password.get_secret_value(),
            db=s.mysql_database,
            minsize=0,
            maxsize=s.db_pool_max_size,
            connect_timeout=s.db_connect_timeout_seconds,
            charset="utf8mb4",
            autocommit=True,
        )

    def connection(self) -> AbstractAsyncContextManager[Connection]:
        """Borrow a connection from the pool."""
        if self._pool is None:
            raise RuntimeError("The database pool is not open")
        return self._pool.acquire()

    async def ping(self) -> bool:
        """Return True if a connection can be acquired and answers a ping."""
        if self._pool is None:
            return False
        try:
            async with asyncio.timeout(self._settings.db_connect_timeout_seconds):
                async with self._pool.acquire() as connection:
                    await connection.ping(reconnect=False)
        except (pymysql.err.Error, OSError, TimeoutError):
            return False
        return True

    async def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            await self._pool.wait_closed()
            self._pool = None


def get_database(request: Request) -> Database:
    """FastAPI dependency: the `Database` created by the composition root."""
    database: Database = request.app.state.database
    return database
