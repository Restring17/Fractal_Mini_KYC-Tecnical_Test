"""Correlation ID, request log and last-resort error handler (RNF-09, RNF-13, RNF-16)."""

import logging
from time import perf_counter
from uuid import uuid4

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.shared.logs import request_id_var
from app.shared.problems import INTERNAL_ERROR, problem_response

REQUEST_ID_HEADER = "X-Request-ID"

_logger = logging.getLogger(__name__)


class RequestContextMiddleware:
    """Must run inside `CORSMiddleware`.

    A FastAPI handler for `Exception` runs outside it, so its 500 has no CORS headers and the
    browser hides the response from the frontend. It also re-raises the error, and Uvicorn would
    log it again without the request ID.
    """

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        # Never taken from the client, who could repeat an ID or forge log entries with it.
        request_id = uuid4().hex
        status: int | None = None

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        token = request_id_var.set(request_id)
        started_at = perf_counter()
        try:
            await self._app(scope, receive, send_with_id)
        except Exception as error:
            _logger.error("Unhandled error", exc_info=error)
            if status is not None:
                raise  # The response has started: the server can only close the connection.
            await problem_response(INTERNAL_ERROR)(scope, receive, send_with_id)
        finally:
            # The path without the query string, which can hold names, emails and DNIs.
            elapsed_ms = (perf_counter() - started_at) * 1000
            _logger.info("%s %s %s %.0f ms", scope["method"], scope["path"], status, elapsed_ms)
            request_id_var.reset(token)
