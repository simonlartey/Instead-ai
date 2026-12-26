"""Numbers about how the app runs, for whoever looks after it.

Labels hold only fixed words: the method, the route as it is written in
the code, and the status. What people type, and who they are, never gets
here. See docs/adr/0023-metrics.md.
"""

import os
import time
from hmac import compare_digest

from flask import Blueprint, Flask, Response, abort, current_app, g, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from prometheus_client.multiprocess import MultiProcessCollector
from sqlalchemy import event

from app.extensions import db
from app.waiting import WaitingWork


# 0.5 seconds is the goal for the pages of a business.
REQUEST_SECONDS = (
    0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10
)
QUERY_SECONDS = (
    0.0005, 0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5
)
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
# They run every few seconds and would hide the requests of people.
NOT_COUNTED = {"health", "metrics"}

metrics_bp = Blueprint("metrics", __name__)


class Metrics:
    """One set for each app, so that tests don't share their numbers."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "instead_http_requests",
            "Requests that were answered.",
            ("method", "route", "status"),
            registry=self.registry,
        )
        self.request_seconds = Histogram(
            "instead_http_request_seconds",
            "Time until the answer was ready.",
            ("method", "route"),
            buckets=REQUEST_SECONDS,
            registry=self.registry,
        )
        self.open_requests = Gauge(
            "instead_http_requests_open",
            "Requests that are being answered now.",
            multiprocess_mode="livesum",
            registry=self.registry,
        )
        self.query_seconds = Histogram(
            "instead_database_query_seconds",
            "Time of one database statement.",
            buckets=QUERY_SECONDS,
            registry=self.registry,
        )
        self.connections = Gauge(
            "instead_database_connections_used",
            "Database connections that are in use now.",
            multiprocess_mode="livesum",
            registry=self.registry,
        )


def set_up_metrics(app: Flask) -> None:
    """Count requests and queries. This has to run before other checks."""

    metrics = Metrics()
    app.extensions["metrics"] = metrics

    app.before_request(_start_request)
    app.after_request(_finish_request)
    app.teardown_request(_close_request)


def watch_database(app: Flask) -> None:
    """Count connections and time queries of the app's own database."""

    metrics: Metrics = app.extensions["metrics"]

    with app.app_context():
        engine = db.engine

    @event.listens_for(engine, "checkout")
    def take(*_) -> None:
        metrics.connections.inc()

    @event.listens_for(engine, "checkin")
    def give_back(*_) -> None:
        metrics.connections.dec()

    @event.listens_for(engine, "before_cursor_execute")
    def start(_connection, _cursor, _sql, _values, context, _many) -> None:
        context.instead_started_at = time.perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def finish(_connection, _cursor, _sql, _values, context, _many) -> None:
        metrics.query_seconds.observe(
            time.perf_counter() - context.instead_started_at
        )


def _start_request() -> None:
    if request.blueprint in NOT_COUNTED:
        return

    g.is_counted = True
    g.counted_from = time.perf_counter()
    current_app.extensions["metrics"].open_requests.inc()


def _finish_request(response: Response) -> Response:
    if "is_counted" not in g:
        return response

    metrics: Metrics = current_app.extensions["metrics"]
    # An unknown path or method can hold anything, so it is not repeated.
    route = request.url_rule.rule if request.url_rule else "unknown"
    method = request.method if request.method in METHODS else "other"

    metrics.requests.labels(method, route, response.status_code).inc()
    metrics.request_seconds.labels(method, route).observe(
        time.perf_counter() - g.counted_from
    )

    return response


def _close_request(_error: BaseException | None = None) -> None:
    if g.pop("is_counted", False):
        current_app.extensions["metrics"].open_requests.dec()


@metrics_bp.get("/metrics")
def show_metrics() -> Response:
    """Show all numbers to whoever knows the token. Others get 404."""

    token = current_app.config.get("METRICS_TOKEN", "")
    given = request.headers.get("Authorization", "")

    if not token or not compare_digest(
        given.encode(), f"Bearer {token}".encode()
    ):
        abort(404)

    response = Response(_write_numbers(), content_type=CONTENT_TYPE_LATEST)
    response.headers["Cache-Control"] = "no-store"

    return response


def _write_numbers() -> bytes:
    app = current_app._get_current_object()
    waiting = CollectorRegistry()
    waiting.register(WaitingWork(app))

    if "PROMETHEUS_MULTIPROC_DIR" in os.environ:
        # Of all processes. See gunicorn.conf.py.
        counted = CollectorRegistry()
        MultiProcessCollector(counted)
    else:
        counted = app.extensions["metrics"].registry

    return generate_latest(counted) + generate_latest(waiting)
