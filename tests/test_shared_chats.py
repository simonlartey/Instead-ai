"""A chat goes on in another process and after a restart."""

import json
import os
from uuid import uuid4

import pytest
import redis

from app import create_app
from app.extensions import db
from app.models import User
from app.models.conversation_message import MessageRole
from app.models.search_intent import NearbyPoint, SearchIntent
from app.models.search_session import SearchSession
from app.models.stated_time import StatedTime
from app.providers.places.errors import PlacesProviderError
from app.repositories.shared_search_session import (
    SharedSearchSessionRepository,
    delete_chats,
)
from app.schemas.search import SearchFilters, SearchLocation
from app.services.search_service import current_time
from tests.conftest import TestConfig


REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://127.0.0.1:56379/1")
SECRETS = ("Sample", "Google Street", "44.123", "place-from-google")


@pytest.fixture()
def store():
    client = redis.Redis.from_url(REDIS_URL)
    yield client
    delete_chats(client, OWNER)
    client.close()


OWNER = 987_654


def new_chat():
    now = current_time()
    chat = SearchSession(
        owner_id=OWNER,
        original_query="a quiet cafe near the library, past midnight",
        intent=SearchIntent(
            original_query="a quiet cafe",
            search_query="quiet cafe",
            preferences=("quiet",),
            soft_needs=("quiet",),
            price_levels=("cheap",),
            near_place="the library",
            near_point=NearbyPoint(44.123, -69.9, "1 Google Street"),
            open_at=StatedTime("past midnight", 0, 60, asked_at=now),
        ),
        location=SearchLocation(latitude=44.5, longitude=-69.6),
        filters=SearchFilters(price_levels=(1, 2), open_now=True),
        places=[{"id": "place-from-google", "name": "Sample"}],
        ranked_places=[{"id": "place-from-google", "name": "Sample"}],
    )
    chat.add_message(MessageRole.USER, "a quiet cafe")
    chat.add_message(MessageRole.ASSISTANT, "The first is Sample.")

    return chat


def test_another_process_gets_all_but_the_places(store):
    chat = new_chat()
    one = SharedSearchSessionRepository(store)
    two = SharedSearchSessionRepository(store)
    one.save(chat)
    found = two.get(chat.session_id, OWNER)

    assert found.has_places is False
    assert found.ranked_places == found.places == []
    assert found.original_query == chat.original_query
    assert (found.location, found.filters) == (chat.location, chat.filters)
    assert found.intent.near_point is None
    assert found.intent.open_at == chat.intent.open_at
    assert found.intent.preferences == ("quiet",)
    assert [m.content for m in found.conversation_history] == ["a quiet cafe"]
    # The one that has the places goes on with them.
    assert one.get(chat.session_id, OWNER) is chat


def test_nothing_from_google_is_in_redis(store):
    chat = new_chat()
    SharedSearchSessionRepository(store).save(chat)
    [key] = store.scan_iter(f"instead:chat:{OWNER}:*")
    saved = store.get(key).decode()

    assert not any(secret in saved for secret in SECRETS)
    assert json.loads(saved)["query"] == chat.original_query
    assert 7100 < store.ttl(key) <= 7200


def test_old_places_are_not_used_for_a_newer_version(store):
    chat = new_chat()
    one = SharedSearchSessionRepository(store)
    two = SharedSearchSessionRepository(store)
    one.save(chat)
    copy = two.get(chat.session_id, OWNER)
    copy.add_message(MessageRole.USER, "cheaper")
    copy.has_places = True
    two.save(copy)

    found = one.get(chat.session_id, OWNER)
    assert found.has_places is False
    assert found.conversation_history[-1].content == "cheaper"
    assert two.get(chat.session_id, OWNER) is copy


def test_only_the_owner_finds_it(store):
    chat = new_chat()
    repository = SharedSearchSessionRepository(store)
    repository.save(chat)

    assert repository.get(chat.session_id, OWNER + 1) is None
    assert repository.get("*", OWNER) is None


def test_without_redis_a_chat_stays_in_its_process(store, caplog):
    chat = new_chat()
    stopped = redis.Redis(port=1)
    one = SharedSearchSessionRepository(stopped)
    one.save(chat)

    assert one.get(chat.session_id, OWNER) is chat
    assert SharedSearchSessionRepository(stopped).get(
        chat.session_id, OWNER
    ) is None
    assert "stays in this process" in caplog.text
    assert "quiet" not in caplog.text


def test_all_chats_of_one_person_can_be_deleted(store):
    repository = SharedSearchSessionRepository(store)
    chats = [new_chat(), new_chat()]
    other = new_chat()
    # A number that starts the same.
    other.owner_id = OWNER * 10

    for chat in (*chats, other):
        repository.save(chat)

    delete_chats(store, OWNER)
    fresh = SharedSearchSessionRepository(store)
    assert [fresh.get(c.session_id, OWNER) for c in chats] == [None, None]
    assert fresh.get(other.session_id, other.owner_id) is not None
    delete_chats(store, other.owner_id)


# In the app


class SharedConfig(TestConfig):
    REDIS_URL = REDIS_URL
    # Nobody else has these counts.
    SECRET_KEY = f"secret {uuid4()}"


@pytest.fixture()
def processes(database):
    """Two processes of one app, and the browser of one person."""

    apps = [create_app(SharedConfig), create_app(SharedConfig)]

    with apps[0].app_context():
        user = User(email="student@example.com", display_name="Student")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    browsers = [app.test_client() for app in apps]

    for browser in browsers:
        with browser.session_transaction() as session:
            session["user_id"] = user_id

    yield apps, browsers

    delete_chats(apps[0].extensions["redis"], user_id)

    for app in apps:
        with app.app_context():
            db.session.remove()
            db.engine.dispose()

    # The limiter belongs to all apps, and other tests count in memory.
    create_app(TestConfig)


def start(browser):
    answer = browser.post(
        "/api/v1/search", json={"query": "a quiet cafe with wifi"}
    )
    assert answer.status_code == 200

    return answer.json


def test_a_chat_goes_on_in_the_other_process(processes):
    _, (one, two) = processes
    search = start(one)
    path = f"/api/v1/search/{search['search_id']}"

    opened = two.get(path)
    assert opened.status_code == 200
    assert opened.json["results"] == search["results"]
    assert opened.json["query"] == search["query"]

    follow_up = two.post(f"{path}/continue", json={"message": "only cheap"})
    assert follow_up.status_code == 200

    back = one.get(path).json
    said = [
        item["content"]
        for item in back["conversation_history"]
        if item["role"] == "user"
    ]
    assert said == ["a quiet cafe with wifi", "only cheap"]


def test_places_are_looked_up_once(processes, monkeypatch):
    apps, (one, two) = processes
    path = f"/api/v1/search/{start(one)['search_id']}"
    provider = apps[1].extensions["places_provider"]
    real, calls = provider.search, []

    def search(**values):
        calls.append(values)
        return real(**values)

    monkeypatch.setattr(provider, "search", search)
    two.get(path)
    two.get(path)

    assert len(calls) == 1


def test_places_that_cannot_be_looked_up(processes, monkeypatch):
    apps, (one, two) = processes
    path = f"/api/v1/search/{start(one)['search_id']}"

    def fail(**_):
        raise PlacesProviderError("down")

    monkeypatch.setattr(
        apps[1].extensions["places_provider"], "search", fail
    )

    assert two.get(path).status_code == 503
    assert one.get(path).status_code == 200


def test_searching_goes_on_without_redis(processes):
    apps, (one, _) = processes
    apps[0].extensions["search_session_repository"]._redis = redis.Redis(
        port=1
    )
    path = f"/api/v1/search/{start(one)['search_id']}"

    assert one.get(path).status_code == 200
    assert one.post(
        f"{path}/continue", json={"message": "only cheap"}
    ).status_code == 200
