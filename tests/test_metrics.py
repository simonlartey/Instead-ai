"""Numbers about requests and the database, without anything private."""

import re
import threading

import pytest

from app import create_app
from app.extensions import db
from app.startup import StartupError
from tests.conftest import TestConfig


TOKEN = "test-metrics-token-0123456789-0123456789"


class MetricsConfig(TestConfig):
    METRICS_TOKEN = TOKEN


@pytest.fixture()
def counted(database):
    app = create_app(MetricsConfig)

    @app.get("/broken/<name>")
    def break_it(name):
        raise RuntimeError(name)

    app.config["PROPAGATE_EXCEPTIONS"] = False
    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def read(app):
    answer = app.test_client().get(
        "/metrics", headers={"Authorization": f"Bearer {TOKEN}"}
    )
    assert answer.status_code == 200
    assert answer.headers["Cache-Control"] == "no-store"

    return answer.text


def find(text, name, **labels):
    """Return one number. The order of the labels does not matter."""

    for line in text.splitlines():
        match = re.fullmatch(rf"{name}(?:{{(.*)}})? (\S+)", line)

        if match and dict(
            re.findall(r'(\w+)="([^"]*)"', match[1] or "")
        ) == labels:
            return float(match[2])

    return None


def test_only_whoever_knows_the_token(counted, client):
    guest = counted.test_client()

    for headers in (
        {},
        {"Authorization": "Bearer wrong"},
        {"Authorization": TOKEN},
        {"Authorization": "Bearer t\u00f6ken"},
    ):
        assert guest.get("/metrics", headers=headers).status_code == 404

    # An app without a token has no such page, also for an empty one.
    assert client.get(
        "/metrics", headers={"Authorization": "Bearer "}
    ).status_code == 404


def test_requests_are_counted_by_route(counted):
    guest = counted.test_client()
    guest.get("/api/v1/businesses/7/offers")
    guest.get("/api/v1/businesses/8/offers")
    guest.get("/health/live")
    guest.get("/broken/one")
    text = read(counted)

    offers = "/api/v1/businesses/<int:business_id>/offers"
    assert find(
        text, "instead_http_requests_total",
        method="GET", route=offers, status="401",
    ) == 2
    assert find(
        text, "instead_http_request_seconds_count", method="GET", route=offers
    ) == 2
    assert find(
        text, "instead_http_requests_total",
        method="GET", route="/broken/<name>", status="500",
    ) == 1
    # A request that failed is not open any more.
    assert find(text, "instead_http_requests_open") == 0
    assert "/health" not in text and 'route="/metrics"' not in text


def test_nothing_private_gets_into_a_label(counted):
    guest = counted.test_client()
    guest.get("/reset/secret-token?email=student@example.com")
    guest.open("/secret-path", method="SECRET-METHOD")
    guest.post("/api/v1/search?q=ramen", json={"query": "secret ramen"})
    guest.get("/broken/secret-name")
    text = read(counted)

    for private in ("secret", "SECRET", "ramen", "student", "?"):
        assert private not in text

    assert find(
        text, "instead_http_requests_total",
        method="GET", route="unknown", status="404",
    ) == 1


def test_the_database_is_watched(counted):
    before = find(read(counted), "instead_database_query_seconds_count")

    with counted.app_context():
        db.session.execute(db.text("SELECT 1"))
        used = find(read(counted), "instead_database_connections_used")
        db.session.remove()

    text = read(counted)
    assert used == 1
    assert find(text, "instead_database_connections_used") == 0
    # It can be more, because a new connection is tested first.
    assert find(text, "instead_database_query_seconds_count") > before


def test_an_open_request_is_seen(counted):
    is_open, may_end = threading.Event(), threading.Event()

    @counted.before_request
    def wait():
        from flask import request

        if request.path == "/health-of-nothing":
            is_open.set()
            may_end.wait(5)

    thread = threading.Thread(
        target=lambda: counted.test_client().get("/health-of-nothing")
    )
    thread.start()
    assert is_open.wait(5)
    open_requests = find(read(counted), "instead_http_requests_open")
    may_end.set()
    thread.join()

    assert open_requests == 1
    assert find(read(counted), "instead_http_requests_open") == 0


def test_a_stopped_database_does_not_hide_the_numbers():
    class Stopped(MetricsConfig):
        SQLALCHEMY_DATABASE_URI = "postgresql://nobody@127.0.0.1:1/x"

    assert "instead_http_requests_open 0.0" in read(create_app(Stopped))


def test_a_short_token_is_refused():
    class Short(MetricsConfig):
        METRICS_TOKEN = "short"

    with pytest.raises(StartupError, match="METRICS_TOKEN"):
        create_app(Short)
