from unittest.mock import Mock

import pytest

from app import create_app
from app.extensions import db
from app.models import User
from tests.conftest import TestConfig


SEARCH = {"query": "Quiet cafe near campus"}


@pytest.mark.parametrize(
    ("method", "path"),
    (
        ("post", "/api/v1/search"),
        ("get", "/api/v1/search/example"),
        ("post", "/api/v1/search/example/continue"),
        ("post", "/api/v1/discovery"),
        ("post", "/api/v1/discovery/photos"),
        ("get", "/api/v1/place-photo"),
    ),
)
def test_search_endpoints_require_sign_in(client, method, path):
    response = getattr(client, method)(path)

    assert response.status_code == 401
    assert (
        response.get_json()["error"]["code"]
        == "authentication_required"
    )


def test_signed_out_search_does_not_call_provider(app, client):
    class FailingProvider:
        def search(self, **kwargs):
            raise AssertionError("Provider must not be called.")

    app.extensions["places_provider"] = FailingProvider()

    assert (
        client.post("/api/v1/search", json=SEARCH).status_code
        == 401
    )


@pytest.fixture()
def limited_app():
    class LimitedConfig(TestConfig):
        SEARCH_RATE_LIMIT = "2 per minute"
        DISCOVERY_PHOTO_RATE_LIMIT = "1 per hour"

    app = create_app(LimitedConfig)

    with app.app_context():
        db.create_all()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


def sign_in(app, email):
    with app.app_context():
        user = User(email=email, display_name="Student")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client = app.test_client()

    with client.session_transaction() as session:
        session["user_id"] = user_id

    return client


def test_searches_and_follow_ups_share_one_limit(limited_app):
    client = sign_in(limited_app, "one@example.com")

    search = client.post("/api/v1/search", json=SEARCH)
    session_id = search.get_json()["search_id"]
    follow_up = client.post(
        f"/api/v1/search/{session_id}/continue",
        json={"message": "Which is closest?"},
    )
    blocked = client.post("/api/v1/search", json=SEARCH)

    assert search.status_code == 200
    assert follow_up.status_code == 200
    assert blocked.status_code == 429
    assert (
        blocked.get_json()["error"]["code"]
        == "rate_limit_exceeded"
    )


def test_rate_limit_is_separate_for_each_user(limited_app):
    first = sign_in(limited_app, "one@example.com")
    second = sign_in(limited_app, "two@example.com")

    for _ in range(3):
        last = first.post("/api/v1/search", json=SEARCH)

    assert last.status_code == 429
    assert (
        second.post("/api/v1/search", json=SEARCH).status_code
        == 200
    )


def test_photo_limit_does_not_stop_collections(limited_app):
    client = sign_in(limited_app, "photos@example.com")
    data = {
        "collection": "students",
        "location": {"latitude": 44.552, "longitude": -69.6317},
    }

    statuses = [
        client.post(path, json=data).status_code
        for path in (
            "/api/v1/discovery/photos",
            "/api/v1/discovery/photos",
            "/api/v1/discovery",
        )
    ]

    assert statuses == [200, 429, 200]


def request_chat(client, action, chat_id):
    if action == "read":
        return client.get(f"/api/v1/search/{chat_id}")

    return client.post(
        f"/api/v1/search/{chat_id}/continue",
        json={"message": "Which one is cheaper?"},
    )


@pytest.mark.parametrize("action", ("read", "continue"))
def test_only_the_owner_can_open_a_chat(app, action):
    owner = sign_in(app, "owner@example.com")
    other = sign_in(app, "other@example.com")
    chat_id = owner.post("/api/v1/search", json=SEARCH).get_json()[
        "search_id"
    ]
    before = owner.get(f"/api/v1/search/{chat_id}").get_json()
    providers = {
        name: app.extensions[name]
        for name in (
            "assistant_provider",
            "conversation_orchestrator",
            "places_provider",
        )
    }
    unused = {name: Mock() for name in providers}
    app.extensions.update(unused)

    response = request_chat(other, action, chat_id)
    missing = request_chat(other, action, "missing")

    assert response.status_code == missing.status_code == 404
    assert response.get_json() == missing.get_json()
    assert all(not mock.mock_calls for mock in unused.values())

    app.extensions.update(providers)

    assert owner.get(f"/api/v1/search/{chat_id}").get_json() == before
    assert request_chat(owner, action, chat_id).status_code == 200


def test_signed_out_users_cannot_open_a_chat(app):
    owner = sign_in(app, "owner@example.com")
    chat_id = owner.post("/api/v1/search", json=SEARCH).get_json()[
        "search_id"
    ]
    visitor = app.test_client()

    for action in ("read", "continue"):
        assert request_chat(visitor, action, chat_id).status_code == 401
