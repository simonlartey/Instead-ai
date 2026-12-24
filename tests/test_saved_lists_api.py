import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import SavedList, SavedListPlace, SavedPlace, User


URL = "/api/v1/saved-lists"


def create(client, name="Date night"):
    return client.post(URL, json={"name": name})


def save(client, *place_ids):
    client.post(
        "/api/v1/saved-places",
        json={"place_ids": list(place_ids)},
    )


def add(client, list_id, *place_ids):
    return client.post(
        f"{URL}/{list_id}/places",
        json={"place_ids": list(place_ids)},
    )


def lists(client):
    return {
        item["name"]: item["place_ids"]
        for item in client.get(URL).get_json()["lists"]
    }


@pytest.fixture
def other_client(app):
    with app.app_context():
        other = User(email="other@example.com", display_name="Other")
        db.session.add(other)
        db.session.commit()
        other_id = other.id

    client = app.test_client()

    with client.session_transaction() as session:
        session["user_id"] = other_id

    return client


def test_a_list_can_be_made_renamed_and_deleted(signed_in_client):
    response = create(signed_in_client, "  Date   night ")
    list_id = response.get_json()["created_id"]

    assert response.status_code == 201
    assert lists(signed_in_client) == {"Date night": []}

    signed_in_client.patch(
        f"{URL}/{list_id}",
        json={"name": "date NIGHT"},
    )
    assert lists(signed_in_client) == {"date NIGHT": []}

    response = signed_in_client.delete(f"{URL}/{list_id}")
    assert response.get_json() == {"lists": []}


def test_a_place_can_be_in_more_than_one_list(signed_in_client):
    save(signed_in_client, "place-1", "place-2")
    first = create(signed_in_client, "Food").get_json()["created_id"]
    second = create(signed_in_client, "Boston").get_json()["created_id"]

    add(signed_in_client, first, "place-1", "place-2")
    add(signed_in_client, second, "place-1")
    # Adding twice changes nothing.
    assert add(signed_in_client, second, "place-1").status_code == 200

    assert lists(signed_in_client) == {
        "Boston": ["place-1"],
        "Food": ["place-1", "place-2"],
    }


def test_taking_a_place_out_or_deleting_a_list_keeps_it_saved(
    signed_in_client,
):
    save(signed_in_client, "place-1", "place-2")
    list_id = create(signed_in_client).get_json()["created_id"]
    add(signed_in_client, list_id, "place-1", "place-2")

    signed_in_client.post(
        f"{URL}/{list_id}/places/remove",
        json={"place_ids": ["place-1"]},
    )
    assert lists(signed_in_client) == {"Date night": ["place-2"]}

    signed_in_client.delete(f"{URL}/{list_id}")
    saved = signed_in_client.get("/api/v1/saved-places").get_json()
    assert set(saved["place_ids"]) == {"place-1", "place-2"}


def test_a_place_that_is_no_longer_saved_leaves_its_lists(
    signed_in_client,
):
    save(signed_in_client, "place-1")
    list_id = create(signed_in_client).get_json()["created_id"]
    add(signed_in_client, list_id, "place-1")

    signed_in_client.post(
        "/api/v1/saved-places/remove",
        json={"place_ids": ["place-1"]},
    )

    assert lists(signed_in_client) == {"Date night": []}


def test_only_saved_places_can_be_added(signed_in_client):
    save(signed_in_client, "place-1")
    list_id = create(signed_in_client).get_json()["created_id"]

    response = add(signed_in_client, list_id, "place-1", "not-saved")

    assert response.status_code == 409
    assert lists(signed_in_client) == {"Date night": []}


def test_a_place_removed_while_it_is_added_is_refused(
    app,
    signed_in_client,
):
    save(signed_in_client, "place-1")
    list_id = create(signed_in_client).get_json()["created_id"]

    def remove_elsewhere(session, *_):
        with db.engine.begin() as other_device:
            other_device.execute(db.delete(SavedPlace))

    with app.app_context():
        event.listen(db.session, "before_flush", remove_elsewhere, once=True)

        try:
            response = add(signed_in_client, list_id, "place-1")
        finally:
            if event.contains(db.session, "before_flush", remove_elsewhere):
                event.remove(db.session, "before_flush", remove_elsewhere)

    assert response.status_code == 409
    assert lists(signed_in_client) == {"Date night": []}


@pytest.mark.parametrize(
    "name",
    (
        "\U0001f468\u200d\U0001f469\u200d\U0001f467 trips",
        "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
    ),
)
def test_names_can_hold_joined_characters(signed_in_client, name):
    assert create(signed_in_client, name).status_code == 201
    assert lists(signed_in_client) == {name: []}


def test_names_are_used_once_per_person(signed_in_client, other_client):
    create(signed_in_client, "Food")
    other_id = create(signed_in_client, "Boston").get_json()["created_id"]

    assert create(signed_in_client, "food").status_code == 409
    assert (
        signed_in_client.patch(
            f"{URL}/{other_id}",
            json={"name": "FOOD"},
        ).status_code
        == 409
    )
    assert create(other_client, "Food").status_code == 201


def test_the_number_of_lists_is_limited(signed_in_client):
    for number in range(20):
        assert create(signed_in_client, f"List {number}").status_code == 201

    assert create(signed_in_client, "One more").status_code == 409


def test_other_people_cannot_see_or_change_a_list(
    signed_in_client,
    other_client,
):
    save(signed_in_client, "place-1")
    save(other_client, "place-1")
    list_id = create(signed_in_client).get_json()["created_id"]
    add(signed_in_client, list_id, "place-1")

    responses = (
        other_client.patch(f"{URL}/{list_id}", json={"name": "Mine"}),
        other_client.delete(f"{URL}/{list_id}"),
        add(other_client, list_id, "place-1"),
        other_client.post(
            f"{URL}/{list_id}/places/remove",
            json={"place_ids": ["place-1"]},
        ),
    )

    assert {response.status_code for response in responses} == {404}
    assert lists(other_client) == {}
    assert lists(signed_in_client) == {"Date night": ["place-1"]}


@pytest.mark.parametrize(
    "payload",
    (
        None,
        [],
        {},
        {"name": 5},
        {"name": "  "},
        {"name": "x" * 41},
        {"name": "a\u0000b"},
        {"name": "\u200d"},
    ),
)
def test_invalid_names_are_rejected(signed_in_client, payload):
    list_id = create(signed_in_client).get_json()["created_id"]

    assert signed_in_client.post(URL, json=payload).status_code == 400
    assert (
        signed_in_client.patch(
            f"{URL}/{list_id}",
            json=payload,
        ).status_code
        == 400
    )


def test_lists_require_sign_in(client):
    assert client.get(URL).status_code == 401
    assert create(client).status_code == 401
    assert client.patch(f"{URL}/1", json={"name": "A"}).status_code == 401
    assert client.delete(f"{URL}/1").status_code == 401
    assert add(client, 1, "place-1").status_code == 401


def test_the_database_keeps_a_list_to_its_owners_places(app):
    with app.app_context():
        owner = User(email="a@example.com", display_name="A")
        other = User(email="b@example.com", display_name="B")
        db.session.add_all([owner, other])
        db.session.flush()
        saved_list = SavedList(user_id=owner.id, name="Food")
        db.session.add_all(
            [
                saved_list,
                SavedPlace(user_id=other.id, place_id="place-1"),
            ]
        )
        db.session.flush()
        db.session.add(
            SavedListPlace(
                list_id=saved_list.id,
                place_id="place-1",
                user_id=other.id,
            )
        )

        with pytest.raises(IntegrityError):
            db.session.commit()

        db.session.rollback()


def test_privacy_page_mentions_lists(client):
    assert "names of your lists" in client.get("/privacy").text
