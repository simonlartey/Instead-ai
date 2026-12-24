import pytest

from app.extensions import db
from app.models import User


URL = "/api/v1/saved-places"


def save(client, *place_ids):
    return client.post(URL, json={"place_ids": list(place_ids)})


def remove(client, *place_ids):
    return client.post(
        f"{URL}/remove",
        json={"place_ids": list(place_ids)},
    )


def saved_ids(client):
    return client.get(URL).get_json()["place_ids"]


def test_places_can_be_saved_listed_and_removed(signed_in_client):
    assert saved_ids(signed_in_client) == []

    assert save(signed_in_client, "place-1").status_code == 200
    save(signed_in_client, "place-2", "place-3")

    assert saved_ids(signed_in_client) == [
        "place-3",
        "place-2",
        "place-1",
    ]

    response = remove(signed_in_client, "place-2")

    assert response.get_json() == {
        "place_ids": ["place-3", "place-1"],
    }


def test_saving_and_removing_can_be_repeated(signed_in_client):
    for _ in range(2):
        response = save(signed_in_client, "place-1", "place-1")

        assert response.get_json()["place_ids"] == ["place-1"]

    for _ in range(2):
        response = remove(signed_in_client, "place-1")

        assert response.status_code == 200
        assert response.get_json()["place_ids"] == []


def test_saved_places_are_limited(signed_in_client):
    save(signed_in_client, *(f"place-{n}" for n in range(99)))

    response = save(signed_in_client, "new-1", "new-2")

    assert response.status_code == 409
    assert response.get_json()["error"]["code"] == (
        "saved_places_full"
    )
    assert len(saved_ids(signed_in_client)) == 99

    assert save(signed_in_client, "new-1").status_code == 200
    assert save(signed_in_client, "new-1").status_code == 200
    assert save(signed_in_client, "new-2").status_code == 409


def test_people_only_see_and_change_their_own_places(
    app,
    signed_in_client,
):
    save(signed_in_client, "place-1")

    with app.app_context():
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    other_client = app.test_client()

    with other_client.session_transaction() as session:
        session["user_id"] = other_id

    assert saved_ids(other_client) == []

    remove(other_client, "place-1")

    assert saved_ids(signed_in_client) == ["place-1"]


@pytest.mark.parametrize("path", ("", "/remove"))
@pytest.mark.parametrize(
    "payload",
    (
        None,
        [],
        {},
        {"place_ids": "place-1"},
        {"place_ids": []},
        {"place_ids": [5]},
        {"place_ids": [""]},
        {"place_ids": [".."]},
        {"place_ids": ["place/1"]},
        {"place_ids": ["place-1\n"]},
        {"place_ids": ["x" * 256]},
        {"place_ids": ["place-1"] * 101},
    ),
)
def test_invalid_requests_are_rejected(
    signed_in_client,
    path,
    payload,
):
    response = signed_in_client.post(URL + path, json=payload)

    assert response.status_code == 400


def test_saved_places_require_sign_in(client):
    assert client.get(URL).status_code == 401
    assert save(client, "place-1").status_code == 401
    assert remove(client, "place-1").status_code == 401


def test_privacy_page_explains_saved_places(client):
    html = client.get("/privacy").text

    assert 'id="saved-places"' in html
    assert "until you remove them" in html
