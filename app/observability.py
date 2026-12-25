"""Request ids and JSON logs that leave out what people type."""

import json
import logging
import re
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, g, has_request_context, request
from flask.logging import wsgi_errors_stream


PROJECT = Path(__file__).parents[1]
REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{8,64}")
EMAIL = re.compile(r"[^\s@<>\"'=]+@[^\s@<>\"']+")
URL_QUERY = re.compile(r"\?[^\s\"']+")

access_log = logging.getLogger("app.access")


class JsonFormatter(logging.Formatter):
    """
    Write one JSON object per line.

    Exceptions are named with their place in the code but not with
    their message, because it can repeat what someone searched for.
    """

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(
                record.created, timezone.utc
            ).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": _remove_private_parts(record.getMessage()),
        }

        if has_request_context() and "request_id" in g:
            entry["request_id"] = g.request_id

        entry.update(getattr(record, "fields", {}))

        if record.exc_info and record.exc_info[0]:
            entry["error"] = record.exc_info[0].__name__
            entry["error_at"] = _find_places(record.exc_info[2])

        return json.dumps(entry, ensure_ascii=False)


class JsonHandler(logging.StreamHandler):
    """Its own class, so that it is added only once."""


def set_up_observability(app: Flask) -> None:
    set_up_logging()

    app.before_request(_start_request)
    app.after_request(_finish_request)

    # Flask would log the path, which can hold a token.
    app.log_exception = lambda exc_info: app.logger.error(
        "Unhandled error.", exc_info=exc_info
    )


def set_up_logging() -> None:
    root = logging.getLogger()

    if not any(isinstance(handler, JsonHandler) for handler in root.handlers):
        handler = JsonHandler(wsgi_errors_stream)
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)

    logging.getLogger("app").setLevel(logging.INFO)

    server_log = logging.getLogger("werkzeug")

    if _is_not_a_request_line not in server_log.filters:
        server_log.addFilter(_is_not_a_request_line)


def _is_not_a_request_line(record: logging.LogRecord) -> bool:
    """Drop the development server's own lines, which show full URLs."""

    return '"%s" %s %s' not in str(record.msg)


def _start_request() -> None:
    given = request.headers.get("X-Request-ID", "")

    g.request_id = (
        given if REQUEST_ID.fullmatch(given) else uuid.uuid4().hex
    )
    g.started_at = time.perf_counter()


def _finish_request(response):
    response.headers["X-Request-ID"] = g.request_id

    # These run every few seconds, so only failures are logged.
    is_routine = request.blueprint in {"health", "metrics"}

    if is_routine and response.status_code < 400:
        return response

    access_log.info(
        "request",
        extra={
            "fields": {
                "method": request.method,
                "route": request.url_rule.rule if request.url_rule else None,
                "status": response.status_code,
                "duration_ms": round(
                    (time.perf_counter() - g.started_at) * 1000, 1
                ),
            }
        },
    )

    return response


def _remove_private_parts(message: str) -> str:
    return EMAIL.sub("[email]", URL_QUERY.sub("?[removed]", message))


def _find_places(trace) -> list[str]:
    """List the lines of this project that an error passed through."""

    return [
        f"{Path(frame.filename).relative_to(PROJECT)}:{frame.lineno}"
        for frame in traceback.extract_tb(trace)
        if Path(frame.filename).is_relative_to(PROJECT)
    ]
