"""Size limit for request bodies, applied while they are read."""

from collections.abc import Callable

from fastapi import HTTPException, Request
from starlette.types import Message


def limit_body(request: Request, max_bytes: int, error: Callable[[], HTTPException]) -> Request:
    """Return a request that stops reading the body at the limit.

    It must be an `HTTPException`, because FastAPI turns any other error while parsing into a
    400. FastAPI's `max_body_size` is not used because it answers in plain text when the declared
    size is too large, not with Problem Details.
    """
    declared = request.headers.get("content-length", "")
    if declared.isdecimal() and int(declared) > max_bytes:
        raise error()
    received = 0

    async def receive() -> Message:
        nonlocal received
        message = await request.receive()
        received += len(message.get("body", b""))
        if received > max_bytes:
            raise error()
        return message

    return Request(request.scope, receive)
