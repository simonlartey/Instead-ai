import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from sqlalchemy import select

from app import create_app
from app.demand import measurements
from app.demand.events import person_code
from app.demand.measurements import MeasurementSender, find_community
from app.extensions import db
from app.models import ConsentRecord, DemandEvent, User
from app.models.search_intent import SearchIntent
from app.schemas.search import SearchLocation
from app.startup import StartupError
from tests.conftest import TestConfig
from tests.test_demand_api import add_community, area, share  # noqa: F401
from tests.test_event_contract import fits


SECRET = "a-secret-for-tests-only-0123456789"
HERE = {"latitude": 44.5, "longitude": -69.6}
SEARCH = {"query": "my private words for coffee", "location": HERE}


class EventsService(ThreadingHTTPServer):
    """Stands in for the Go service."""

    def __init__(self):
        self.requests = []
        self.status = 201
        self.delay = 0
        super().__init__(("127.0.0.1", 0), Handler)

    @property
    def address(self):
        return f"http://127.0.0.1:{self.server_port}"


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.requests.append(
            (self.path, dict(self.headers), json.loads(body))
        )
        time.sleep(self.server.delay)
        self.send_response(self.server.status)
        self.end_headers()

    def log_message(self, *_):
        pass


@pytest.fixture()
def service():
    server = EventsService()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture()
def sender(app, service):
    sender = MeasurementSender(service.address, SECRET, timeout=0.3)
    app.extensions["measurement_sender"] = sender

    return sender


def test_a_finished_search_of_someone_who_shares_is_sent(
    app, signed_in_client, area, share, service, sender  # noqa: F811
):
    share(True)
    response = signed_in_client.post(
        "/api/v1/search",
        json=SEARCH,
        headers={"X-Request-ID": "request-12345"},
    )
    sender.close()

    assert response.status_code == 200
    [(path, headers, event)] = service.requests
    assert path == "/internal/events"
    assert headers["Authorization"] == f"Bearer {SECRET}"
    assert headers["X-Request-ID"] == "request-12345"
    assert fits(event)
    assert event["event_type"] == "search_completed"
    assert event["community_id"] == area

    text = json.dumps(event)
    for private in ("private", "student@example.com", "44.5", "-69.6"):
        assert private not in text

    with app.app_context():
        consent = db.session.scalars(select(ConsentRecord)).one()
        assert event["person_code"] == person_code(consent.id)
        # The Go service saves it, never both.
        assert db.session.scalar(select(DemandEvent)) is None

    assert sender.missed == 0


def test_nothing_is_sent_without_consent(
    signed_in_client, area, share, service, sender  # noqa: F811
):
    signed_in_client.post("/api/v1/search", json=SEARCH)
    share(True)
    share(False)
    signed_in_client.post("/api/v1/search", json=SEARCH)
    sender.close()

    assert service.requests == []


@pytest.mark.parametrize(
    "location", (None, {"latitude": 42.35, "longitude": -71.06})
)
def test_a_search_outside_every_area_is_not_sent(
    signed_in_client, area, share, service, sender, location  # noqa: F811
):
    share(True)
    body = {"query": "coffee"} | ({"location": location} if location else {})

    assert (
        signed_in_client.post("/api/v1/search", json=body).status_code == 200
    )
    sender.close()

    assert service.requests == []


def test_a_search_near_a_named_place_is_not_sent(
    app, signed_in_client, area, share, service, sender  # noqa: F811
):
    share(True)

    with app.test_request_context():
        app.preprocess_request()
        user = db.session.scalar(select(User))

        for near_place in ("Logan Airport", None):
            measurements.record_finished_search(
                user,
                SearchIntent("x", "x", near_place=near_place),
                SearchLocation(**HERE),
            )
            sender.close()
            assert len(service.requests) == (near_place is None)


def test_a_search_is_not_slowed_by_a_slow_service(
    signed_in_client, area, share, service, sender  # noqa: F811
):
    share(True)
    signed_in_client.post("/api/v1/search", json=SEARCH)
    sender.close()
    service.delay = 1
    started = time.perf_counter()

    for _ in range(3):
        response = signed_in_client.post("/api/v1/search", json=SEARCH)
        assert response.status_code == 200

    assert time.perf_counter() - started < 0.9
    sender.close()
    assert sender.missed == 3


def test_a_search_works_while_the_service_is_stopped(
    app, signed_in_client, area, share, caplog  # noqa: F811
):
    sender = MeasurementSender("http://127.0.0.1:1", SECRET)
    app.extensions["measurement_sender"] = sender
    share(True)

    with caplog.at_level(logging.WARNING):
        for _ in range(2):
            response = signed_in_client.post("/api/v1/search", json=SEARCH)
            assert response.status_code == 200
        sender.close()

    assert sender.missed == 2
    fields = [
        record.fields
        for record in caplog.records
        if record.name == measurements.__name__
    ]
    assert [item["missed_total"] for item in fields] == [1, 2]
    assert fields[0]["reason"] == "ConnectionError"


def test_a_database_error_does_not_stop_a_search(
    signed_in_client, area, share, service, sender, monkeypatch  # noqa: F811
):
    def fail(*_):
        db.session.execute(db.text("SELECT * FROM no_such_table"))

    share(True)
    monkeypatch.setattr(measurements, "find_consent", fail)

    assert (
        signed_in_client.post("/api/v1/search", json=SEARCH).status_code
        == 200
    )
    assert service.requests == []


def test_refused_and_waiting_events_are_counted(service):
    service.status = 503
    service.delay = 0.1
    sender = MeasurementSender(service.address, SECRET, room=2)

    for number in range(10):
        sender.send({"id": number}, "request-12345")

    sender.close()

    assert len(service.requests) < 10
    assert sender.missed == 10


def test_events_that_wait_when_the_app_stops_are_counted(service):
    service.delay = 0.5
    sender = MeasurementSender(service.address, SECRET)

    for number in range(3):
        sender.send({"id": number}, "request-12345")

    sender.close(patience=0.1)

    assert sender.missed == 3


def test_the_nearest_area_is_used(app):
    with app.app_context():
        far = add_community("Far", latitude=44.6, longitude=-69.6)
        near = add_community("Near", latitude=44.51, longitude=-69.6)
        add_community("Invented", is_synthetic=True, latitude=44.5)
        user = User(email="a@example.com", display_name="A", is_synthetic=False)

        def find(latitude):
            found = find_community(user, SearchLocation(latitude, -69.6))
            return found and found.id

        assert find(44.5) == near
        assert find(44.6) == far
        assert find(45.5) is None


@pytest.mark.parametrize(
    ("url", "secret", "message"),
    (
        ("events:8080", SECRET, "must start with http"),
        ("http://events:8080", "", "EVENTS_SERVICE_SECRET"),
        ("http://events:8080", "short", "EVENTS_SERVICE_SECRET"),
        ("http://events:8080", "replace-with-" + "x" * 40, "random value"),
        ("http://events:8080", "same" * 10, "must differ"),
    ),
)
def test_unsafe_service_settings_stop_the_start(url, secret, message):
    class Config(TestConfig):
        SECRET_KEY = "same" * 10
        EVENTS_SERVICE_URL = url
        EVENTS_SERVICE_SECRET = secret

    with pytest.raises(StartupError, match=message):
        create_app(Config)


def test_the_service_is_optional(app):
    assert "measurement_sender" not in app.extensions

    class Config(TestConfig):
        EVENTS_SERVICE_URL = "http://events:8080/"
        EVENTS_SERVICE_SECRET = SECRET

    assert "measurement_sender" in create_app(Config).extensions
