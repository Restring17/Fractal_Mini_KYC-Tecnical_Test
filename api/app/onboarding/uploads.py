"""Size limit for uploads, which never touch the disk (RF-ONB-09, RF-REG-06)."""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.formparsers import MultiPartParser

from app.shared.body_limit import limit_body

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
# Room for the email and the multipart headers.
_MAX_REQUEST_BYTES = MAX_DOCUMENT_BYTES + 64 * 1024

# By default, Starlette moves files over 1 MB to a temporary file, and FastAPI has no setting
# for it. No file can reach this size, so the image stays in memory.
MultiPartParser.spool_max_size = _MAX_REQUEST_BYTES


class FileTooLargeError(HTTPException):
    """An `HTTPException`, because FastAPI turns any other error while parsing into a 400."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


class LimitedUploadRoute(APIRoute):
    """Stop reading the body at the limit, before FastAPI parses the form."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()

        async def handle_limited(request: Request) -> Response:
            return await handle(limit_body(request, _MAX_REQUEST_BYTES, FileTooLargeError))

        return handle_limited
