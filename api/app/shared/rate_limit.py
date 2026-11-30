"""Requests per minute and client IP (RNF-15), counted in the memory of this process."""

import time
from collections.abc import Mapping
from ipaddress import IPv6Address, IPv6Network, ip_address
from math import ceil
from typing import Any

from limits import RateLimitItem
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.shared.problems import Problem, problem_response, problem_responses

RATE_LIMITED = Problem(429, "rate_limited", "Too many requests. Wait before trying again.")
# For the `responses` of each limited route, because FastAPI does not know about the middleware.
RATE_LIMITED_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: response
    | {
        "headers": {
            "Retry-After": {
                "description": "Seconds to wait before trying again.",
                "schema": {"type": "integer", "minimum": 1},
            }
        }
    }
    for status, response in problem_responses(RATE_LIMITED).items()
}

# Usually a single customer gets a whole /64, so it could use a new address for each request.
_IPV6_CLIENT_PREFIX = 64
_UNKNOWN_CLIENT = "unknown"


class RateLimitMiddleware:
    """Reject the excess before reading the body, which a decorator or a dependency cannot do.

    Must run inside `RequestContextMiddleware` and `CORSMiddleware`, so the rejection has a
    request ID and the browser can read it. `limits` is indexed by method and path.
    """

    def __init__(self, app: ASGIApp, limits: Mapping[tuple[str, str], RateLimitItem]) -> None:
        self._app = app
        self._limits = limits
        self._limiter = MovingWindowRateLimiter(MemoryStorage())

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = None
        if scope["type"] == "http":
            limit = self._limits.get((scope["method"], scope["path"]))
        if limit is None:
            await self._app(scope, receive, send)
            return

        key = (scope["path"], _client_key(scope))
        if self._limiter.hit(limit, *key):
            await self._app(scope, receive, send)
            return

        reset_at = self._limiter.get_window_stats(limit, *key).reset_time
        # `limits` still rejects when the window has just ended, so the wait is never zero.
        retry_after = max(1, ceil(reset_at - time.time()))
        response = problem_response(RATE_LIMITED, headers={"Retry-After": str(retry_after)})
        await response(scope, receive, send)


def _client_key(scope: Scope) -> str:
    """Identify the client. Railway's edge sets `X-Real-IP`, the only header used.

    `X-Forwarded-For` can end with the IP of another proxy. Without exactly one valid
    `X-Real-IP`, use the connection's IP. Connections without a valid IP share one counter.
    """
    values = Headers(scope=scope).getlist("x-real-ip")
    real_ip = _group(values[0]) if len(values) == 1 else None
    if real_ip is not None:
        return real_ip
    client = scope.get("client")
    return (_group(client[0]) if client else None) or _UNKNOWN_CLIENT


def _group(ip: str) -> str | None:
    """Return the IPv4 address or the IPv6 network, or `None` if the IP is not valid."""
    try:
        address = ip_address(ip)
    except ValueError:
        return None
    if not isinstance(address, IPv6Address):
        return str(address)
    if address.ipv4_mapped:
        # All of them are in the same /64.
        return str(address.ipv4_mapped)
    return str(IPv6Network((int(address), _IPV6_CLIENT_PREFIX), strict=False))
