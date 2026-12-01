import asyncio
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import Any

from app.shared.database import Connection, Cursor, Pool


class FakeConnection:
    def __init__(self, error: BaseException | None = None) -> None:
        self._error = error

    def cursor(self) -> AbstractAsyncContextManager[Cursor]:
        raise self._error or NotImplementedError

    async def ping(self, reconnect: bool = True) -> None:
        if self._error is not None:
            raise self._error


class FakePool:
    def __init__(self, error: BaseException | None = None, delay: float = 0) -> None:
        self._error = error
        self._delay = delay
        self.closed = False
        self.waited = False

    def acquire(self) -> AbstractAsyncContextManager[Connection]:
        @asynccontextmanager
        async def _acquire() -> AsyncGenerator[Connection]:
            await asyncio.sleep(self._delay)
            yield FakeConnection(self._error)

        return _acquire()

    def close(self) -> None:
        self.closed = True

    async def wait_closed(self) -> None:
        self.waited = True


class RecordingPoolFactory:
    def __init__(self, pool: FakePool) -> None:
        self.pool = pool
        self.kwargs: dict[str, Any] = {}

    async def __call__(self, **kwargs: Any) -> Pool:
        self.kwargs = kwargs
        return self.pool


class FakeDatabase:
    def __init__(self, healthy: bool = True) -> None:
        self.healthy = healthy
        self.connected = False
        self.closed = False

    async def connect(self) -> None:
        self.connected = True

    async def ping(self) -> bool:
        return self.healthy

    async def close(self) -> None:
        self.closed = True
