"""T-28: response times on the deployment (RNF-01 to RNF-04). Method and results: README.md.

Run it from `api/`, with the seed of `performance_seed.py` already loaded. The samples and the
results stay outside the repository:

    uv run python spikes/performance_measurements.py --samples DIR --out FILE preflight
    uv run python spikes/performance_measurements.py --samples DIR --out FILE run --url URL \
        --spend-quota
    uv run python spikes/performance_measurements.py --samples DIR --out FILE report

`preflight` only checks the samples locally. `run` sends real requests, one at a time: they use
the Gemini quota and record attempts. Each request is written to the file before it is sent and
is never repeated, so running it again only sends the ones that are missing.

The rules were set before measuring: the p95 is the 19th of the 20 sorted times, and an error,
an unexpected answer or a missing one counts as infinite.
"""

import argparse
import json
import math
import os
import random
import ssl
import sys
import time
from collections.abc import Callable
from pathlib import Path
from statistics import median
from typing import Any, NamedTuple

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.onboarding.adapters.opencv_image import OpenCvImageInspector
from app.onboarding.domain.errors import BlurryImageError
from app.shared.config import Settings

QUESTIONS = Path(__file__).resolve().parents[1] / "tests/faq_chat/data/faq_questions.es.json"
SHARP = (
    "000522 000626 000648 000654 000713 000725 000726 000727 000801 000803 000805 000806".split()
)
BLURRY = "000828 000829 000839 000840 000841 000852 000853 000853_1 000854".split()

LOAD_EMAIL = "t28-load@example.com"
SEED_EMAIL = "t28-seed-0001@example.com"
SEED_DNI = "99000001"
SEED_ATTEMPTS = 1000
PAGE_SIZE = 20

SAMPLES = 20
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_GETS = 200
MAX_POSTS = 100
SECONDS_BETWEEN_POSTS = 7.0
TIMEOUT_SECONDS = 60.0

VERIFICATIONS = "/api/v1/verifications"
FAQ = "/api/v1/faq/questions"
CHECK = "check"  # Requests that are not measured.


class Call(NamedTuple):
    method: str
    path: str
    is_expected: Callable[[int, Any], bool]
    arguments: dict[str, Any]
    label: str = ""


class Group(NamedTuple):
    name: str
    goal_ms: float | None
    reuse_connection: bool = False


HISTORY = ["first page", "last page", "status", "DNI", "email", "detail"]
GROUPS = [
    Group("health (reference)", None),
    *(Group(f"history: {kind}", 500, reuse_connection=True) for kind in HISTORY),
    Group("history: first page, new connection (reference)", None),
    Group("rejection: format", 1500),
    Group("rejection: size", 1500),
    Group("rejection: blurry", 1500),
    Group("FAQ", 6000),
    # Last, because they are the only ones that record attempts.
    Group("submission", 8000),
]


class Ledger:
    """Requests and results, one JSON per line, written to disk at once."""

    def __init__(self, path: Path) -> None:
        self._path = path
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        self.events: list[dict[str, Any]] = [json.loads(line) for line in lines]

    def add(self, **event: Any) -> None:
        with self._path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(event) + "\n")
            file.flush()
            os.fsync(file.fileno())
        self.events.append(event)

    def sent(self, group: str | None = None, method: str | None = None) -> list[dict[str, Any]]:
        return [
            event
            for event in self.events
            if event["event"] == "sent"
            and (group is None or event["group"] == group)
            and (method is None or event["method"] == method)
        ]

    def results(self, group: str) -> dict[int, dict[str, Any]]:
        return {
            event["number"]: event
            for event in self.events
            if event["event"] == "result" and event["group"] == group
        }


class Runner:
    def __init__(self, url: str, ledger: Ledger) -> None:
        self._url = url
        self._ledger = ledger
        # Created once: loading the certificates is not part of the response time.
        self._ssl = ssl.create_default_context()
        self._shared = self._new_client()

    def _new_client(self) -> httpx.Client:
        return httpx.Client(
            base_url=self._url, verify=self._ssl, timeout=TIMEOUT_SECONDS, trust_env=False
        )

    def close(self) -> None:
        self._shared.close()

    def send(self, group: Group, number: int, call: Call) -> tuple[dict[str, Any], Any]:
        self._stay_within_limits(call.method)
        self._ledger.add(
            event="sent", group=group.name, number=number, method=call.method, at=time.time()
        )
        client = self._shared if group.reuse_connection else self._new_client()
        status, body, error = None, None, None
        started_at = time.perf_counter()
        try:
            response = client.request(call.method, call.path, **call.arguments)
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            status = response.status_code
            body = _json(response)
        except httpx.HTTPError as exception:
            elapsed_ms = (time.perf_counter() - started_at) * 1000
            error = type(exception).__name__
        finally:
            if client is not self._shared:
                client.close()
        fields = body if isinstance(body, dict) else {}
        result = {
            "event": "result",
            "group": group.name,
            "number": number,
            "label": call.label,
            "ms": round(elapsed_ms, 1),
            "status": status,
            "ok": error is None and call.is_expected(status or 0, body),
            "error": error,
            # Never the personal data or the answer of the assistant.
            "code": fields.get("code"),
            "outcome": fields.get("status") if call.path == VERIFICATIONS else None,
            "answered": fields.get("answered"),
        }
        self._ledger.add(**result)
        return result, body

    def _stay_within_limits(self, method: str) -> None:
        maximum = {"GET": MAX_GETS, "POST": MAX_POSTS}[method]
        if len(self._ledger.sent(method=method)) >= maximum:
            sys.exit(f"The maximum of {maximum} {method} requests has been reached.")
        if method == "POST":
            posts = self._ledger.sent(method="POST")
            if posts:
                wait = posts[-1]["at"] + SECONDS_BETWEEN_POSTS - time.time()
                time.sleep(max(0.0, min(wait, SECONDS_BETWEEN_POSTS)))
        else:
            time.sleep(0.1)


def _json(response: httpx.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return None


def photo(samples: Path, name: str) -> bytes:
    return (samples / f"IMG_20261201_{name}.jpg.jpeg").read_bytes()


def submission(
    content: bytes, label: str, status: int, code: str | None, mime: str = "image/jpeg"
) -> Call:
    return Call(
        "POST",
        VERIFICATIONS,
        lambda got, body: (
            got == status and isinstance(body, dict) and (code is None or body.get("code") == code)
        ),
        {"data": {"email": LOAD_EMAIL}, "files": {"document": ("document.jpg", content, mime)}},
        label,
    )


def history(params: dict[str, Any], is_page: Callable[[dict[str, Any]], bool]) -> Call:
    return Call(
        "GET",
        VERIFICATIONS,
        lambda got, body: got == 200 and isinstance(body, dict) and is_page(body),
        {"params": params},
    )


def get_first_page() -> Call:
    return history(
        {}, lambda page: page["total"] >= SEED_ATTEMPTS and len(page["items"]) == PAGE_SIZE
    )


def build_calls(samples: Path, total: int, detail_id: str) -> dict[str, list[Call]]:
    last_page = math.ceil(total / PAGE_SIZE)
    noise = random.Random(28).randbytes(MAX_FILE_BYTES)
    pdf = b"%PDF-1.7\n" + noise[: 3 * 1024 * 1024]  # About the size of a photo.
    too_large = b"\xff\xd8\xff\xe0" + noise[:-3]  # A JPEG signature, and one byte too many.
    if len(too_large) != MAX_FILE_BYTES + 1:
        raise AssertionError(len(too_large))
    questions = [
        question
        for question in json.loads(QUESTIONS.read_text(encoding="utf-8"))
        if question["split"] == "calibration"
    ]
    health = Call("GET", "/health", lambda got, _: got == 200, {})
    one = {
        "history: first page": get_first_page(),
        "history: last page": history(
            {"page": last_page}, lambda page: page["total"] == total and len(page["items"]) > 0
        ),
        "history: status": history(
            {"status": "IN_REVIEW"},
            lambda page: (
                len(page["items"]) == PAGE_SIZE
                and all(item["status"] == "IN_REVIEW" for item in page["items"])
            ),
        ),
        "history: DNI": history({"q": SEED_DNI}, lambda page: page["total"] == 2),
        "history: email": history({"q": SEED_EMAIL}, lambda page: page["total"] == 1),
        "history: detail": Call(
            "GET",
            f"{VERIFICATIONS}/{detail_id}",
            lambda got, body: got == 200 and isinstance(body, dict) and body["id"] == detail_id,
            {},
        ),
        "history: first page, new connection (reference)": get_first_page(),
        "health (reference)": health,
        "rejection: format": submission(pdf, "pdf", 415, "unsupported_format"),
        "rejection: size": submission(too_large, "5 MB + 1 byte", 413, "file_too_large"),
    }
    calls = {name: [call] * SAMPLES for name, call in one.items()}
    calls["rejection: blurry"] = [
        submission(photo(samples, name), name, 422, "blurry_image")
        for name in (BLURRY * 3)[:SAMPLES]
    ]
    calls["FAQ"] = [
        Call(
            "POST",
            FAQ,
            lambda got, body: (
                got == 200 and isinstance(body, dict) and isinstance(body.get("answered"), bool)
            ),
            {"json": {"question": question["question"]}},
            f"{question['id']} {question['kind']}",
        )
        for question in questions
    ]
    calls["submission"] = [
        submission(photo(samples, name), name, 201, None) for name in (SHARP * 2)[:SAMPLES]
    ]
    if any(len(calls[group.name]) != SAMPLES for group in GROUPS):
        raise AssertionError("Every group needs 20 requests")
    return calls


def preflight(samples: Path) -> None:
    """Check that the API's own code rejects the blurry photos and accepts the sharp ones."""
    minimum = Settings.model_fields["sharpness_min"].default  # Railway uses the default.
    inspector = OpenCvImageInspector(minimum)
    wrong = []
    for name in SHARP + BLURRY:
        content = photo(samples, name)
        try:
            found = f"accepted ({inspector.inspect(content).sharpness:.0f})"
            rejected = False
        except BlurryImageError:
            found, rejected = "rejected", True
        print(f"{name}: {len(content) / 1024 / 1024:.2f} MB, {found}")
        if rejected != (name in BLURRY) or len(content) > MAX_FILE_BYTES:
            wrong.append(name)
    if wrong:
        sys.exit(f"Unexpected result: {', '.join(wrong)}")
    print(f"As expected, with a minimum sharpness of {minimum:g}.")


def run(samples: Path, ledger: Ledger, url: str) -> None:
    stop_if_a_blurry_photo_was_not_rejected(ledger)
    runner = Runner(url, ledger)
    try:
        # Also opens the connection that the history reuses.
        total, detail_id = find_seed(runner, ledger)
        calls = build_calls(samples, total, detail_id)
        for group in GROUPS:
            done = {event["number"] for event in ledger.sent(group.name)}
            for number, call in enumerate(calls[group.name], start=1):
                if number in done:
                    continue
                result, _ = runner.send(group, number, call)
                mark = "ok" if result["ok"] else "FAILED"
                print(
                    f"{group.name} {number}/{SAMPLES}: {result['ms']:.0f} ms,"
                    f" {result['status'] or result['error']} {result['code'] or ''} {mark}",
                    flush=True,
                )
                stop_if_a_blurry_photo_was_not_rejected(ledger)
    finally:
        runner.close()


def find_seed(runner: Runner, ledger: Ledger) -> tuple[int, str]:
    """Stop before measuring if the seed is not there. Returns the total and a seeded ID."""
    group = Group(CHECK, None, reuse_connection=True)
    found = []
    by_email = history({"q": SEED_EMAIL}, lambda page: page["total"] == 1)
    for call in (get_first_page(), by_email):
        result, body = runner.send(group, len(ledger.sent(CHECK)) + 1, call)
        if not result["ok"]:
            sys.exit(f"The seed was not found ({result['status'] or result['error']}).")
        found.append(body)
    return found[0]["total"], found[1]["items"][0]["id"]


def stop_if_a_blurry_photo_was_not_rejected(ledger: Ledger) -> None:
    """Any other answer could mean that Gemini was called and an attempt was recorded."""
    for result in ledger.results("rejection: blurry").values():
        if result["status"] is not None and not result["ok"]:
            sys.exit(
                f"STOP: a blurry photo got {result['status']} {result['code'] or ''}."
                " Do not continue without reviewing it."
            )


def p95(times: list[float]) -> float:
    """Nearest rank: the 19th of 20."""
    return sorted(times)[math.ceil(0.95 * len(times)) - 1]


def report(ledger: Ledger) -> None:
    print("| Group | Median | p95 | Max | Failed | Goal | Met |")
    print("| :--- | ---: | ---: | ---: | ---: | ---: | :--- |")
    for group in GROUPS:
        results = ledger.results(group.name)
        numbers = [event["number"] for event in ledger.sent(group.name)]
        if len(numbers) != SAMPLES:
            print(f"| {group.name} | incomplete: {len(numbers)} of {SAMPLES} |")
            continue
        times = [_time(results.get(number)) for number in numbers]
        print_row(group.name, times, group.goal_ms)
        if group.name == "FAQ":
            in_domain = [
                _time(result) for result in results.values() if result["label"].endswith("in_domain")
            ]
            print_row(f"FAQ, in-domain only ({len(in_domain)})", in_domain, None)

    print("\nFailed requests:")
    for group in GROUPS:
        results = ledger.results(group.name)
        for event in ledger.sent(group.name):
            result = results.get(event["number"])
            if result is None:
                print(f"- {group.name} {event['number']}: no result was saved")
            elif not result["ok"]:
                print(
                    f"- {group.name} {event['number']} ({result['label']}): {result['ms']:.0f} ms,"
                    f" {result['status'] or result['error']} {result['code'] or ''}"
                )
    submissions = ledger.results("submission").values()
    recorded = sum(result["status"] == 201 for result in submissions)
    print(f"\nGET: {len(ledger.sent(method='GET'))}. POST: {len(ledger.sent(method='POST'))}.")
    print(f"Submissions recorded (201): {recorded}. Use it for `clean --load`.")


def _time(result: dict[str, Any] | None) -> float:
    return result["ms"] if result is not None and result["ok"] else math.inf


def print_row(name: str, times: list[float], goal_ms: float | None) -> None:
    if not times:
        print(f"| {name} | no results |")
        return
    failed = sum(math.isinf(value) for value in times)
    found = p95(times)
    met = "" if goal_ms is None else ("yes" if found <= goal_ms else "NO")
    goal = "" if goal_ms is None else f"{goal_ms:.0f} ms"
    print(
        f"| {name} | {median(times):.0f} ms | {found:.0f} ms | {max(times):.0f} ms"
        f" | {failed} | {goal} | {met} |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="performance_measurements")
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("preflight")
    running = commands.add_parser("run")
    running.add_argument("--url", required=True)
    running.add_argument("--spend-quota", action="store_true", required=True)
    commands.add_parser("report")
    args = parser.parse_args()

    if args.command == "preflight":
        preflight(args.samples)
    elif args.command == "run":
        run(args.samples, Ledger(args.out), args.url)
    else:
        report(Ledger(args.out))


if __name__ == "__main__":
    main()
