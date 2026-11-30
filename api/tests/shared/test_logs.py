import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from app.shared.logs import JsonFormatter, mask_dni, request_id_var

API_ROOT = Path(__file__).parents[2]
DNI = "12345678"


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("12345678", "*****678"),
        ("dni=12345678;", "dni=*****678;"),
        ("DNI12345678x", "DNI*****678x"),
        ("12345678-4", "*****678-4"),
        # DNI and check digit together, or any other long identifier.
        ("123456784", "*****784"),
        ("12345678 and 87654321", "*****678 and *****321"),
        ("Duplicate entry '12345678' for key", "Duplicate entry '*****678' for key"),
    ],
)
def test_mask_dni_keeps_only_the_last_three_digits(text: str, masked: str) -> None:
    assert mask_dni(text) == masked


@pytest.mark.parametrize("text", ["", "port 8000", "1234567", "2026-11-29", "HTTP 503"])
def test_mask_dni_leaves_shorter_numbers_alone(text: str) -> None:
    assert mask_dni(text) == text


def _record(message: str, *args: object, exc: BaseException | None = None) -> logging.LogRecord:
    exc_info = (type(exc), exc, exc.__traceback__) if exc is not None else None
    return logging.LogRecord("app.test", logging.ERROR, __file__, 1, message, args, exc_info)


def _format(record: logging.LogRecord) -> dict[str, Any]:
    line = JsonFormatter().format(record)
    assert "\n" not in line
    entry: dict[str, Any] = json.loads(line)
    return entry


def _raised(error: BaseException, cause: BaseException | None = None) -> BaseException:
    try:
        raise error from cause
    except type(error) as exc:
        return exc


def test_a_record_is_one_json_line() -> None:
    record = _record("first\nsecond")
    record.created = 0.5

    assert _format(record) == {
        "timestamp": "1970-01-01T00:00:00.500+00:00",
        "level": "error",
        "logger": "app.test",
        "message": "first\nsecond",
    }


def test_message_arguments_are_masked() -> None:
    assert _format(_record("document %s", DNI))["message"] == "document *****678"


def test_the_request_id_is_included_and_never_masked() -> None:
    # A hexadecimal id can hold eight digits in a row: masking it would break the correlation.
    request_id = f"abc{DNI}def"
    token = request_id_var.set(request_id)
    try:
        assert _format(_record("hello"))["requestId"] == request_id
    finally:
        request_id_var.reset(token)


def test_an_exception_keeps_its_type_and_location_but_not_its_message() -> None:
    entry = _format(_record("failed", exc=_raised(ValueError("ana@example.com 12345678"))))

    assert entry["exception"].startswith("builtins.ValueError\n")
    assert "in _raised" in entry["exception"]
    assert "ana@example.com" not in entry["exception"]
    assert "678" not in entry["exception"]


def test_a_numeric_error_code_is_kept() -> None:
    entry = _format(_record("failed", exc=_raised(OSError(1062, "Duplicate entry 'ana'"))))

    assert entry["exception"].startswith("builtins.OSError(1062)\n")
    assert "ana" not in entry["exception"]


def test_a_numeric_argument_that_looks_like_a_dni_is_masked() -> None:
    entry = _format(_record("failed", exc=_raised(ValueError(int(DNI)))))

    assert entry["exception"].startswith("builtins.ValueError(*****678)\n")


def test_a_validation_error_does_not_log_the_input() -> None:
    class Body(BaseModel):
        age: int

    values = {"age": "secret-value"}
    with pytest.raises(ValidationError) as caught:
        Body.model_validate(values)

    entry = _format(_record("failed", exc=caught.value))

    assert "secret-value" in str(caught.value)
    assert "ValidationError" in entry["exception"]
    assert "secret-value" not in entry["exception"]


def test_the_explicit_cause_is_logged_without_its_message() -> None:
    error = _raised(RuntimeError("outer"), cause=_raised(KeyError("inner")))

    exception = _format(_record("failed", exc=error))["exception"]

    assert exception.index("builtins.RuntimeError") < exception.index(
        "Caused by: builtins.KeyError"
    )
    assert "outer" not in exception
    assert "inner" not in exception


def test_the_implicit_context_is_logged() -> None:
    error = RuntimeError()
    error.__context__ = KeyError()

    assert "Caused by: builtins.KeyError" in _format(_record("failed", exc=error))["exception"]


def test_a_suppressed_context_is_not_logged() -> None:
    error = RuntimeError()
    error.__context__ = KeyError()
    error.__suppress_context__ = True

    assert "KeyError" not in _format(_record("failed", exc=error))["exception"]


def test_a_cycle_of_causes_ends() -> None:
    first, second = RuntimeError(), KeyError()
    first.__cause__, second.__cause__ = second, first

    exception = _format(_record("failed", exc=first))["exception"]

    assert exception.count("RuntimeError") == 1


def test_exc_info_without_an_active_exception_is_accepted() -> None:
    record = _record("failed")
    record.exc_info = (None, None, None)

    assert _format(record)["exception"] == ""


def _run_configured(code: str) -> subprocess.CompletedProcess[str]:
    """Run code in a new process that has loaded the production logging configuration.

    Doing it in this process would replace the handlers that pytest uses.
    """
    setup = (
        "import logging, uvicorn\n"
        'uvicorn.Config("app.main:create_app", factory=True, log_config="app/logging.json")\n'
    )
    return subprocess.run(  # noqa: S603 (fixed code, no external input)
        [sys.executable, "-c", setup + code],
        cwd=API_ROOT,
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )


@pytest.mark.parametrize("name", ["app.onboarding", "uvicorn.error", "any.library"])
def test_every_logger_writes_masked_json_once(name: str) -> None:
    result = _run_configured(f"logging.getLogger({name!r}).error('document %s', {DNI!r})")

    lines = result.stdout.splitlines()
    assert [json.loads(line)["message"] for line in lines] == ["document *****678"]
    assert result.stderr == ""


def test_only_the_application_and_the_server_log_at_info() -> None:
    # HTTP clients log the request URL at INFO, and their data at DEBUG.
    result = _run_configured(
        "for name in ('app.onboarding', 'uvicorn.error', 'httpx2'):\n"
        "    logging.getLogger(name).info('hello')\n"
    )

    loggers = [json.loads(line)["logger"] for line in result.stdout.splitlines()]
    assert loggers == ["app.onboarding", "uvicorn.error"]


def test_the_uvicorn_access_log_is_off() -> None:
    # It writes the query string, which holds the operator's searches (names, emails, DNIs).
    # Uvicorn skips the access log when its logger has no handlers.
    result = _run_configured("print(logging.getLogger('uvicorn.access').hasHandlers())")

    assert result.stdout.strip() == "False"
