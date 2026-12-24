import json
import logging

import pytest

from app.observability import JsonFormatter, JsonHandler
from app.providers.places.errors import PlacesProviderError


SEARCH = "a private search for ramen"
EMAIL = "student@example.com"


@pytest.fixture()
def lines():
    """Return the log lines as they are written."""

    entries = []
    formatter = JsonFormatter()

    class Recorder(logging.Handler):
        def emit(self, record):
            entries.append(formatter.format(record))

    recorder = Recorder()
    logging.getLogger().addHandler(recorder)
    yield entries
    logging.getLogger().removeHandler(recorder)


def test_a_request_is_logged_without_its_content(
    signed_in_client,
    lines,
):
    response = signed_in_client.post(
        "/api/v1/search?token=secret",
        json={"query": f"{SEARCH} {EMAIL}"},
    )
    entry = json.loads(lines[-1])

    assert entry["method"] == "POST"
    assert entry["route"] == "/api/v1/search"
    assert entry["status"] == response.status_code
    assert entry["duration_ms"] >= 0
    assert entry["request_id"] == response.headers["X-Request-ID"]

    text = "\n".join(lines)
    for private in (SEARCH, EMAIL, "secret", "?"):
        assert private not in text


def test_an_unknown_path_is_not_repeated(client, lines):
    client.get("/reset/secret-token")

    assert json.loads(lines[-1])["route"] is None
    assert "secret-token" not in "\n".join(lines)


def test_failures_are_logged_without_their_message(
    app,
    signed_in_client,
    lines,
):
    class Broken:
        def search(self, **_):
            raise PlacesProviderError(f"No result for {SEARCH}")

    app.extensions["places_provider"] = Broken()
    signed_in_client.post("/api/v1/search", json={"query": SEARCH})

    [error] = [
        entry
        for entry in map(json.loads, lines)
        if entry["level"] == "error"
    ]
    assert error["error"] == "PlacesProviderError"
    assert any(
        place.startswith("app/services/search_service.py:")
        for place in error["error_at"]
    )
    assert SEARCH not in "\n".join(lines)


def test_an_unhandled_error_does_not_show_the_path(app, lines):
    app.config["PROPAGATE_EXCEPTIONS"] = False
    app.testing = False

    @app.get("/broken/<token>")
    def broken(token):
        raise RuntimeError(token)

    response = app.test_client().get("/broken/secret-token")

    assert response.status_code == 500
    assert "X-Request-ID" in response.headers
    assert "secret-token" not in "\n".join(lines)
    assert "RuntimeError" in "\n".join(lines)


@pytest.mark.parametrize(
    ("given", "is_kept"),
    (
        ("abc-DEF_123", True),
        ("a" * 64, True),
        ("short", False),
        ("a" * 65, False),
        ("has spaces in it", False),
        ('"},{"level":"x', False),
    ),
)
def test_only_well_formed_request_ids_are_kept(client, given, is_kept):
    response = client.get("/health/live", headers={"X-Request-ID": given})

    assert (response.headers["X-Request-ID"] == given) is is_kept


def test_health_checks_are_logged_only_when_they_fail(app, client, lines):
    client.get("/health/live")
    assert lines == []

    app.config["ENVIRONMENT"] = "demo"
    client.get("/health/ready")
    assert json.loads(lines[-1])["status"] == 503


def test_emails_and_url_queries_are_removed_from_messages():
    record = logging.LogRecord(
        "x", logging.WARNING, "", 0,
        "Retry https://example.com/a?key=secret for %s", (EMAIL,), None,
    )
    message = json.loads(JsonFormatter().format(record))["message"]

    assert message == "Retry https://example.com/a?[removed] for [email]"


def test_the_handler_is_added_once(app):
    handlers = [
        handler
        for handler in logging.getLogger().handlers
        if isinstance(handler, JsonHandler)
    ]

    assert len(handlers) == 1


def test_the_development_server_does_not_log_urls(app, lines):
    logger = logging.getLogger("werkzeug")

    logger.warning('1.2.3.4 - - [now] "%s" %s %s\n', "GET /?q=secret", 200, 1)

    assert lines == []
