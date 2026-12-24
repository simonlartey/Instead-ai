import pytest

from app import create_app
from app.extensions import db
from app.models import User
from app.providers.places.errors import PlacesProviderError
from tests.conftest import TestConfig


SAVE_URL = "/api/v1/saved-places"
DETAILS_URL = f"{SAVE_URL}/details"


class RecordingProvider:
    def __init__(self, failing=()):
        self.failing = failing
        self.requested = []

    def get_place(self, place_id):
        self.requested.append(place_id)

        if place_id in self.failing:
            raise PlacesProviderError("Not found.")

        return {"id": place_id, "name": f"Name of {place_id}"}

    def get_live_details(self, place_id):
        return {**self.get_place(place_id), "rating": 4.5}


def load(client, *place_ids):
    return client.post(
        DETAILS_URL,
        json={"place_ids": list(place_ids)},
    )


def test_one_failing_place_does_not_break_the_others(
    app,
    signed_in_client,
):
    provider = RecordingProvider(failing=("place-2",))
    app.extensions["places_provider"] = provider
    place_ids = ["place-1", "place-2", "place-3"]
    signed_in_client.post(SAVE_URL, json={"place_ids": place_ids})

    assert provider.requested == []

    response = load(signed_in_client, *place_ids)

    assert response.status_code == 200
    assert response.get_json() == {
        "places": [
            {"id": "place-1", "name": "Name of place-1"},
            {"id": "place-3", "name": "Name of place-3"},
        ],
        "unavailable": ["place-2"],
    }
    assert sorted(provider.requested) == place_ids


def test_places_that_are_not_saved_are_not_looked_up(
    app,
    signed_in_client,
):
    provider = RecordingProvider()
    app.extensions["places_provider"] = provider

    response = load(signed_in_client, "place-1")

    assert response.get_json() == {"places": [], "unavailable": []}
    assert provider.requested == []


def test_details_are_limited_to_25_places(signed_in_client):
    response = load(
        signed_in_client,
        *(f"place-{n}" for n in range(26)),
    )

    assert response.status_code == 400


def test_live_details_are_loaded_only_for_saved_places(
    app,
    signed_in_client,
):
    provider = RecordingProvider()
    app.extensions["places_provider"] = provider
    signed_in_client.post(SAVE_URL, json={"place_ids": ["place-1"]})

    response = signed_in_client.post(
        f"{SAVE_URL}/live-details",
        json={"place_ids": ["place-1", "place-2"]},
    )

    assert response.get_json() == {
        "places": [
            {
                "id": "place-1",
                "name": "Name of place-1",
                "rating": 4.5,
            }
        ],
        "unavailable": [],
    }
    assert provider.requested == ["place-1"]


@pytest.mark.parametrize("path", ("details", "live-details"))
def test_details_require_sign_in(client, path):
    response = client.post(
        f"{SAVE_URL}/{path}",
        json={"place_ids": ["place-1"]},
    )

    assert response.status_code == 401


@pytest.fixture()
def limited_app():
    class LimitedConfig(TestConfig):
        SAVED_PLACES_RATE_LIMIT = "2 per hour"

    app = create_app(LimitedConfig)

    with app.app_context():
        db.create_all()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


def test_details_are_rate_limited(limited_app):
    with limited_app.app_context():
        user = User(email="limited@example.com", display_name="User")
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client = limited_app.test_client()

    with client.session_transaction() as session:
        session["user_id"] = user_id

    assert [
        load(client, "place-1").status_code for _ in range(3)
    ] == [200, 200, 429]
