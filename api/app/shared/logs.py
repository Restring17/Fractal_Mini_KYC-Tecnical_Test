"""JSON logs without personal data (RNF-16). `app/logging.json` applies them to every logger.

The application must never log request bodies, emails, names or images. This formatter is the
safety net: it masks document numbers and leaves out exception messages, because the database
driver and Pydantic quote the data that caused the error.
"""

import json
import logging
import re
import traceback
from contextvars import ContextVar
from datetime import UTC, datetime
from types import TracebackType

# Set for each request by `RequestContextMiddleware`.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Eight digits or more, so a DNI written together with its check digit is also masked.
_LONG_NUMBER = re.compile(r"[0-9]{5,}(?=[0-9]{3})")

_ExcInfo = tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]


def mask_dni(text: str) -> str:
    """Replace every number of eight or more digits, except its last three digits."""
    return _LONG_NUMBER.sub("*****", text)


class JsonFormatter(logging.Formatter):
    """Write each record as one JSON line, so data cannot forge extra log lines."""

    def format(self, record: logging.LogRecord) -> str:
        created = datetime.fromtimestamp(record.created, UTC)
        entry = {
            "timestamp": created.isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": mask_dni(record.getMessage()),
        }
        request_id = request_id_var.get()
        if request_id is not None:
            # Not masked: a hexadecimal id can hold eight digits in a row.
            entry["requestId"] = request_id
        if record.exc_info:
            entry["exception"] = mask_dni(self.formatException(record.exc_info))
        return json.dumps(entry, ensure_ascii=False)

    def formatException(self, ei: _ExcInfo) -> str:  # noqa: N802 (name set by logging)
        """Return the type, numeric code and stack of the exception and its causes."""
        chain: list[BaseException] = []
        error = ei[1]
        while error is not None and error not in chain:
            chain.append(error)
            context = None if error.__suppress_context__ else error.__context__
            error = error.__cause__ or context
        return "Caused by: ".join(_describe(error) for error in chain)


def _describe(error: BaseException) -> str:
    kind = type(error)
    # MySQL and operating system errors start with a code that says what failed.
    code = f"({error.args[0]})" if error.args and isinstance(error.args[0], int) else ""
    stack = "".join(traceback.format_tb(error.__traceback__))
    return f"{kind.__module__}.{kind.__qualname__}{code}\n{stack}"
