import logging
import time
from collections.abc import Callable, Sequence
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI
from limits import RateLimitItemPerMinute

from app.main import create_app
from app.shared.config import Settings
from app.shared.database import Database
from app.shared.rate_limit import RateLimitMiddleware
from tests.onboarding.fakes import FakeExtractor
from tests.shared.fakes import FakeDatabase

ORIGIN = "http://localhost:8080"
SUBMISSIONS = "/api/v1/verifications"
QUESTIONS = "/api/v1/faq/questions"
CONNECTION_IP = "192.0.2.10"
CLIENT_IP = "203.0.113.1"
OTHER_IP = "203.0.113.2"
# An empty submission: it counts, but reaches neither the image adapter nor the AI.
INVALID = 422

Headers = Sequence[tuple[str, str]]


class Clock:
    def __init__(self) -> None:
        self.now = 1_000_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Stop the time, so a slow run cannot change the results."""
    clock = Clock()
    monkeypatch.setattr(time, "time", clock)
    return clock


def _create_app() -> FastAPI:
    app = create_app(
        Settings(allowed_origins=(ORIGIN,)), cast(Database, FakeDatabase()), FakeExtractor()
    )

    # Replace with the real endpoint in T-24.
    @app.post(QUESTIONS)
    async def ask() -> None:  # pyright: ignore[reportUnusedFunction]
        return None

    return app


@pytest.fixture
def app(clock: Clock) -> FastAPI:
    return _create_app()


def _client(app: FastAPI, connection_ip: str = CONNECTION_IP) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, client=(connection_ip, 50000))
    return httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Origin": ORIGIN}
    )


def _real_ip(value: str) -> Headers:
    return [("X-Real-IP", value)]


async def _post(
    app: FastAPI,
    headers: Headers = (),
    *,
    path: str = SUBMISSIONS,
    connection_ip: str = CONNECTION_IP,
) -> httpx.Response:
    async with _client(app, connection_ip) as client:
        return await client.post(path, headers=list(headers))


async def _use_up(
    app: FastAPI, headers: Headers = (), *, connection_ip: str = CONNECTION_IP
) -> None:
    for _ in range(10):
        response = await _post(app, headers, connection_ip=connection_ip)
        assert response.status_code == INVALID


@pytest.mark.parametrize(
    ("path", "limit", "accepted"), [(SUBMISSIONS, 10, INVALID), (QUESTIONS, 20, 200)]
)
async def test_the_request_after_the_limit_is_rejected(
    app: FastAPI, path: str, limit: int, accepted: int
) -> None:
    statuses = [(await _post(app, path=path)).status_code for _ in range(limit + 1)]

    assert statuses == [accepted] * limit + [429]


async def test_each_client_has_its_own_limit(app: FastAPI) -> None:
    await _use_up(app, _real_ip(CLIENT_IP))

    assert (await _post(app, _real_ip(CLIENT_IP))).status_code == 429
    assert (await _post(app, _real_ip(OTHER_IP))).status_code == INVALID


async def test_each_route_has_its_own_limit(app: FastAPI) -> None:
    await _use_up(app)

    assert (await _post(app)).status_code == 429
    assert (await _post(app, path=QUESTIONS)).status_code == 200


async def test_routes_with_the_same_limit_do_not_share_it(clock: Clock) -> None:
    """The real limits differ, and `limits` already counts each amount separately."""
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        limits={
            ("POST", "/first"): RateLimitItemPerMinute(1),
            ("POST", "/second"): RateLimitItemPerMinute(1),
        },
    )

    paths = ["/first", "/first", "/second"]
    statuses = [(await _post(app, path=path)).status_code for path in paths]

    assert statuses == [404, 429, 404]


async def test_each_app_has_its_own_counters(app: FastAPI) -> None:
    await _use_up(app)

    assert (await _post(app)).status_code == 429
    assert (await _post(_create_app())).status_code == INVALID


async def test_the_window_moves_with_each_request(app: FastAPI, clock: Clock) -> None:
    """A fixed window would let all ten requests in at once when it restarts."""
    await _post(app)
    clock.now += 30
    for _ in range(9):
        await _post(app)
    assert (await _post(app)).headers["retry-after"] == "30"

    clock.now += 30.5
    statuses = [(await _post(app)).status_code for _ in range(2)]

    assert statuses == [INVALID, 429]


@pytest.mark.parametrize(
    ("elapsed", "retry_after"), [(0, "60"), (0.5, "60"), (1, "59"), (59.5, "1"), (60, "1")]
)
async def test_retry_after_is_rounded_up_and_never_zero(
    app: FastAPI, clock: Clock, elapsed: float, retry_after: str
) -> None:
    await _use_up(app)
    clock.now += elapsed

    response = await _post(app)

    assert response.status_code == 429
    assert response.headers["retry-after"] == retry_after


async def test_rejected_requests_do_not_extend_the_wait(app: FastAPI, clock: Clock) -> None:
    await _use_up(app)
    clock.now += 30
    for _ in range(10):
        assert (await _post(app)).status_code == 429

    clock.now += 30.5

    assert (await _post(app)).status_code == INVALID


async def test_the_client_ip_is_not_the_connection_ip(app: FastAPI) -> None:
    """On Railway, every connection comes from its proxy."""
    await _use_up(app, _real_ip(CLIENT_IP))

    other_proxy = await _post(app, _real_ip(CLIENT_IP), connection_ip="192.0.2.20")

    assert other_proxy.status_code == 429
    assert (await _post(app)).status_code == INVALID


@pytest.mark.parametrize("headers", [_real_ip(CLIENT_IP), ()], ids=["real-ip", "connection"])
async def test_x_forwarded_for_is_ignored(app: FastAPI, headers: Headers) -> None:
    for number in range(10):
        forwarded = ("X-Forwarded-For", f"198.51.100.{number}")
        assert (await _post(app, [*headers, forwarded])).status_code == INVALID

    response = await _post(app, [*headers, ("X-Forwarded-For", "198.51.100.99")])

    assert response.status_code == 429


@pytest.mark.parametrize(
    "headers",
    [
        _real_ip(""),
        _real_ip("unknown"),
        _real_ip("203.0.113.256"),
        _real_ip(f"{CLIENT_IP}:443"),
        _real_ip(f"{CLIENT_IP}, {OTHER_IP}"),
        [*_real_ip(CLIENT_IP), *_real_ip(OTHER_IP)],
        [*_real_ip(CLIENT_IP), *_real_ip(CLIENT_IP)],
        [*_real_ip(CLIENT_IP), *_real_ip("unknown")],
    ],
)
async def test_an_unreliable_header_falls_back_to_the_connection(
    app: FastAPI, headers: Headers
) -> None:
    await _use_up(app)

    assert (await _post(app, headers)).status_code == 429
    assert (await _post(app, headers, connection_ip="192.0.2.20")).status_code == INVALID


async def test_a_non_ascii_header_falls_back_to_the_connection(app: FastAPI) -> None:
    await _use_up(app)

    async with _client(app) as client:
        response = await client.post(SUBMISSIONS, headers=[(b"X-Real-IP", b"\xff\xb2")])

    assert response.status_code == 429


@pytest.mark.parametrize(
    ("first", "second", "status"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", 429),
        ("2001:db8:1:2::1", "2001:DB8:1:2:0:0:0:1", 429),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", INVALID),
        # Every IPv4-mapped address is in ::/64, so grouping them would join all the clients.
        (f"::ffff:{CLIENT_IP}", f"::ffff:{OTHER_IP}", INVALID),
        (f"::ffff:{CLIENT_IP}", CLIENT_IP, 429),
    ],
)
async def test_ipv6_clients_are_grouped_by_network(
    app: FastAPI, first: str, second: str, status: int
) -> None:
    await _use_up(app, _real_ip(first))

    assert (await _post(app, _real_ip(second))).status_code == status


async def test_the_connection_ip_is_also_grouped_by_network(app: FastAPI) -> None:
    await _use_up(app, connection_ip="2001:db8:1:2::1")

    same_network = await _post(app, connection_ip="2001:db8:1:2::2")
    other_network = await _post(app, connection_ip="2001:db8:1:3::1")

    assert same_network.status_code == 429
    assert other_network.status_code == INVALID


async def test_the_rejection_is_a_problem_that_the_browser_can_read(app: FastAPI) -> None:
    await _use_up(app)

    response = await _post(app)

    assert response.headers["content-type"] == "application/problem+json"
    assert response.headers["access-control-allow-origin"] == ORIGIN
    assert "Retry-After" in response.headers["access-control-expose-headers"]
    assert response.json() == {
        "type": "about:blank",
        "title": "Too Many Requests",
        "status": 429,
        "detail": "Too many requests. Wait before trying again.",
        "code": "rate_limited",
        "requestId": response.headers["x-request-id"],
    }


async def _send_unread(app: FastAPI, client: tuple[str, int] | None) -> int:
    """Send a submission whose body cannot be read and return its status."""
    sent: list[dict[str, Any]] = []

    async def receive() -> dict[str, Any]:
        raise AssertionError("The body was read")

    async def send(message: Any) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": SUBMISSIONS,
        "raw_path": SUBMISSIONS.encode(),
        "root_path": "",
        "query_string": b"",
        "headers": [(b"content-type", b"multipart/form-data; boundary=x")],
        "client": client,
    }
    await app(scope, receive, send)
    return sent[0]["status"]


async def test_the_body_of_a_rejected_request_is_not_read(app: FastAPI) -> None:
    await _use_up(app)

    assert await _send_unread(app, (CONNECTION_IP, 50000)) == 429


async def test_connections_without_an_ip_are_also_limited(app: FastAPI) -> None:
    """For example, Uvicorn has no client IP on a Unix socket."""
    # Reading the body fails, which is a 400 before the limit.
    statuses = [await _send_unread(app, None) for _ in range(11)]

    assert statuses == [400] * 10 + [429]


async def test_connections_with_an_invalid_ip_share_a_counter(app: FastAPI) -> None:
    """For a local connection, Uvicorn takes the IP from `X-Forwarded-For`, whatever it says."""
    await _use_up(app, connection_ip="unknown")

    assert (await _post(app, connection_ip="another-value")).status_code == 429
    assert (await _post(app)).status_code == INVALID


def _preflight(client: httpx.AsyncClient) -> Any:
    return client.options(SUBMISSIONS, headers={"Access-Control-Request-Method": "POST"})


def _get(client: httpx.AsyncClient) -> Any:
    # An invalid page, so it never reaches the database.
    return client.get(SUBMISSIONS, params={"page": 0})


@pytest.mark.parametrize(("send", "status"), [(_preflight, 200), (_get, INVALID)])
async def test_only_post_requests_count(
    app: FastAPI, send: Callable[[httpx.AsyncClient], Any], status: int
) -> None:
    async with _client(app) as client:
        for _ in range(11):
            assert (await send(client)).status_code == status
        await _use_up(app)
        assert (await _post(app)).status_code == 429

        assert (await send(client)).status_code == status


async def test_a_trailing_slash_does_not_avoid_the_limit(app: FastAPI) -> None:
    await _use_up(app)

    async with _client(app) as client:
        response = await client.post(f"{SUBMISSIONS}/", follow_redirects=True)

    assert response.status_code == 429


async def test_the_client_ip_is_not_logged(app: FastAPI, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        await _use_up(app, _real_ip(CLIENT_IP))
        await _post(app, _real_ip(CLIENT_IP))

    assert f"POST {SUBMISSIONS} 429" in caplog.text
    assert CLIENT_IP not in caplog.text
    assert CONNECTION_IP not in caplog.text
