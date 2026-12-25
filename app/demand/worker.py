"""The worker that turns delivered events into totals.

    python -m app.demand.worker

It reads event IDs from the Redis Stream that the Go relay fills. An ID
is confirmed to Redis only after its result is committed, so a worker
that stops at any moment loses nothing.
"""

import json
import logging
import os
import signal
import socket
import threading
import time
from collections import Counter
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from uuid import UUID

import redis
from flask import Flask
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.demand.handling import (
    UnknownVersionError,
    give_up,
    handle_event,
    send_again,
)
from app.demand.totals import close_old_days
from app.extensions import db
from app.observability import set_up_logging
from app.outages import is_outage
from app.worker_metrics import WorkerMetrics
from config import Config


# Not __name__, which is "__main__" when this file is started.
logger = logging.getLogger("app.demand.worker")

GROUP = "totals"
BATCH = 20
# An event is given up after this many tries that failed.
MAX_TRIES = 5
# And after this many deliveries that ended without an answer, because
# it may be what stops the worker.
MAX_DELIVERIES = 20
CLEANUP_SECONDS = 3600
LONGEST_PAUSE = 30
# The health check fails when the loop has been quiet for this long.
LONGEST_SILENCE = 60


class Worker:
    def __init__(
        self,
        client: redis.Redis,
        stream: str,
        name: str,
        *,
        retry_seconds: float = 30,
        repair_seconds: float = 300,
        block_seconds: float = 2,
    ) -> None:
        self.counts: Counter = Counter()
        self.metrics = WorkerMetrics()
        self.last_beat = time.monotonic()
        self._client = client
        self._stream = stream
        self._name = name
        self._retry_seconds = retry_seconds
        self._repair_seconds = repair_seconds
        self._block_seconds = block_seconds
        self._has_group = False
        self._next_repair = 0.0
        self._next_cleanup = 0.0

    def run(self, stop: threading.Event) -> None:
        """Work until told to stop. An outage only makes it wait."""

        failures = 0

        while not stop.is_set():
            self.last_beat = time.monotonic()

            try:
                self.step()
                failures = 0
            except (redis.RedisError, SQLAlchemyError) as error:
                db.session.rollback()
                self._has_group = False
                failures += 1
                self.metrics.record_outage()
                logger.error(
                    "The worker waits and tries again.",
                    extra={"fields": {"error": type(error).__name__}},
                )
                stop.wait(min(2 ** (failures - 1), LONGEST_PAUSE))
            finally:
                db.session.remove()

        self._leave()

    def step(self) -> int:
        """Handle one batch, and return its size."""

        # Take nothing from Redis that can't be saved.
        db.session.execute(text("SELECT 1"))
        db.session.rollback()
        self._create_group()

        messages = self._take_over()
        is_taken_over = bool(messages)

        if not messages:
            messages = self._read()

        for message_id, fields in messages:
            self._handle(message_id, fields, is_taken_over)

        self._do_chores(is_idle=not messages)

        return len(messages)

    def _create_group(self) -> None:
        if self._has_group:
            return

        try:
            # From the start, so that events already there are not missed.
            self._client.xgroup_create(
                self._stream, GROUP, id="0", mkstream=True
            )
        except redis.ResponseError as error:
            if "BUSYGROUP" not in str(error):
                raise

        self._has_group = True

    def _take_over(self) -> list:
        """Get what failed a while ago, or what a stopped worker left."""

        answer: Any = self._client.xautoclaim(
            self._stream,
            GROUP,
            self._name,
            min_idle_time=int(self._retry_seconds * 1000),
            count=BATCH,
        )

        return answer[1]

    def _read(self) -> list:
        answer: Any = self._client.xreadgroup(
            GROUP,
            self._name,
            {self._stream: ">"},
            count=BATCH,
            block=int(self._block_seconds * 1000),
        )

        return answer[0][1] if answer else []

    def _handle(
        self,
        message_id: str,
        fields: dict[str, str] | None,
        is_taken_over: bool,
    ) -> None:
        try:
            event_id = UUID((fields or {}).get("event_id", ""))
        except ValueError:
            # Nothing can be found with it, so trying again is useless.
            self._count("malformed")
            self._confirm(message_id)
            return

        if (
            is_taken_over
            and self._count_deliveries(message_id) >= MAX_DELIVERIES
        ):
            self._give_up(message_id, event_id, "no answer from the worker")
            return

        started = time.monotonic()

        try:
            result = handle_event(event_id, self._name)
        except UnknownVersionError:
            self._give_up(message_id, event_id, "unknown schema version")
            return
        except Exception as error:
            if isinstance(error, DBAPIError) and is_outage(error):
                raise

            self.metrics.record(
                "event", time.monotonic() - started, done=0, failed=1
            )

            if self._count_deliveries(message_id) >= MAX_TRIES:
                self._give_up(message_id, event_id, type(error).__name__)
            else:
                # Not confirmed, so it is taken over after a while.
                self._count("retried")
                logger.warning(
                    "An event will be tried again.",
                    extra={"fields": {"error": type(error).__name__}},
                )

            return

        self._count(result)
        self.metrics.record("event", time.monotonic() - started)
        self._confirm(message_id)

    def _give_up(
        self, message_id: str, event_id: UUID, reason: str
    ) -> None:
        give_up(event_id, reason)
        self._count("failed")
        self._confirm(message_id)
        logger.error(
            "An event was put on the failed list.",
            extra={"fields": {"reason": reason}},
        )

    def _confirm(self, message_id: str) -> None:
        self._client.xack(self._stream, GROUP, message_id)

    def _count_deliveries(self, message_id: str) -> int:
        waiting: Any = self._client.xpending_range(
            self._stream, GROUP, min=message_id, max=message_id, count=1
        )

        return waiting[0]["times_delivered"] if waiting else 0

    def _count(self, name: str, number: int = 1) -> None:
        self.counts[str(name)] += number

    def _do_chores(self, *, is_idle: bool) -> None:
        now = time.monotonic()

        if now >= self._next_cleanup:
            close_old_days()
            self._next_cleanup = now + CLEANUP_SECONDS

        # While others wait to be read, an event without a receipt is
        # late and not lost.
        if is_idle and now >= self._next_repair:
            sent = send_again(timedelta(seconds=self._repair_seconds))
            self._next_repair = now + min(self._repair_seconds, 60)

            if sent:
                self._count("sent_again", sent)
                logger.warning(
                    "Events without a receipt are sent again.",
                    extra={"fields": {"count": sent}},
                )

    def _leave(self) -> None:
        """Remove this worker's name if it left nothing unfinished."""

        try:
            for item in self._client.xinfo_consumers(self._stream, GROUP):
                if item["name"] == self._name and not item["pending"]:
                    self._client.xgroup_delconsumer(
                        self._stream, GROUP, self._name
                    )
        except redis.RedisError:
            # Another worker takes over what is left.
            pass


class HealthServer(ThreadingHTTPServer):
    """Answers /health/live, /health/ready and /metrics."""

    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        app: Flask,
        worker: Worker,
        client: redis.Redis,
    ) -> None:
        self.app = app
        self.worker = worker
        self.client = client
        super().__init__(address, _HealthHandler)

    def is_live(self) -> bool:
        return time.monotonic() - self.worker.last_beat < LONGEST_SILENCE

    def is_ready(self) -> bool:
        try:
            self.client.ping()

            with self.app.app_context():
                db.session.execute(text("SELECT 1"))
        except (redis.RedisError, SQLAlchemyError):
            return False

        return self.is_live()


class _HealthHandler(BaseHTTPRequestHandler):
    server: HealthServer

    def do_GET(self) -> None:
        if self.path == "/metrics":
            self._answer(200, "text/plain", self._show_metrics())
        elif self.path == "/health/live":
            self._answer_health(self.server.is_live(), "ok")
        elif self.path == "/health/ready":
            self._answer_health(self.server.is_ready(), "ready")
        else:
            self._answer(404, "text/plain", "")

    def _show_metrics(self) -> str:
        worker = self.server.worker
        lines = [
            f'instead_worker_events_total{{result="{name}"}} {count}\n'
            for name, count in sorted(worker.counts.items())
        ]

        return "".join(lines) + worker.metrics.show()

    def _answer_health(self, is_good: bool, status: str) -> None:
        self._answer(
            200 if is_good else 503,
            "application/json",
            json.dumps({"status": status if is_good else "not ready"}),
        )

    def _answer(self, code: int, content_type: str, body: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, *_: Any) -> None:
        """Health checks are not worth a line."""


def create_worker_app() -> Flask:
    """Return an app with the database and nothing else, not even keys."""

    app = Flask("worker")
    app.config.update(
        SQLALCHEMY_DATABASE_URI=Config.SQLALCHEMY_DATABASE_URI,
        SQLALCHEMY_ENGINE_OPTIONS=Config.SQLALCHEMY_ENGINE_OPTIONS,
    )
    db.init_app(app)

    return app


def main() -> None:
    set_up_logging()

    if not Config.SQLALCHEMY_DATABASE_URI or not Config.REDIS_URL:
        raise SystemExit("Set DATABASE_URL and REDIS_URL.")

    stop = threading.Event()

    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())

    client = redis.Redis.from_url(
        Config.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=10,
    )
    worker = Worker(
        client,
        os.environ.get("EVENTS_STREAM", "instead:events"),
        f"{socket.gethostname()}-{os.getpid()}"[:64],
        retry_seconds=float(os.environ.get("WORKER_RETRY_SECONDS", 30)),
        repair_seconds=float(os.environ.get("WORKER_REPAIR_SECONDS", 300)),
    )
    app = create_worker_app()
    port = int(os.environ.get("WORKER_HEALTH_PORT", 8080))
    server = HealthServer(("0.0.0.0", port), app, worker, client)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    logger.info("Counting events.")

    with app.app_context():
        worker.run(stop)

    logger.info("Stopped.")


if __name__ == "__main__":
    main()
