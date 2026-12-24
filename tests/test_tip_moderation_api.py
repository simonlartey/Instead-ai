from datetime import datetime

import pytest

from app.extensions import db
from app.models import PlaceTip, TipStatus, User
from app.providers.places.errors import PlacesProviderError


ADMIN_EMAIL = "admin@example.com"


def add_user(app, email):
    with app.app_context():
        user = User(
            email=email,
            display_name="Secret Writer",
            google_sub=f"google-{email}",
        )
        db.session.add(user)
        db.session.commit()

        return user.id


def sign_in(client, user_id):
    with client.session_transaction() as session:
        session["user_id"] = user_id


@pytest.fixture()
def admin_client(app, client):
    app.config["ADMIN_EMAILS"] = {ADMIN_EMAIL}
    sign_in(client, add_user(app, ADMIN_EMAIL))

    return client


@pytest.fixture()
def author_id(app):
    return add_user(app, "writer@colby.edu")


def add_tip(app, author_id, **overrides):
    values = {
        "place_id": "place-1",
        "text": "Ask for the student menu.",
        "author_id": author_id,
    }
    values.update(overrides)

    with app.app_context():
        tip = PlaceTip(**values)
        db.session.add(tip)
        db.session.commit()

        return tip.id


def test_pending_tips_are_listed_oldest_first_without_the_author(
    app,
    admin_client,
    author_id,
):
    first = add_tip(app, author_id)
    second = add_tip(app, author_id, place_id="place-2")
    add_tip(
        app,
        author_id,
        place_id="place-3",
        status=TipStatus.APPROVED,
    )

    response = admin_client.get("/api/v1/admin/tips/pending")
    data = response.get_json()

    assert response.status_code == 200
    assert data["tip_count"] == 2
    assert [tip["id"] for tip in data["tips"]] == [first, second]
    assert set(data["tips"][0]) == {
        "id",
        "place_id",
        "place_name",
        "text",
        "created_at",
    }
    assert datetime.fromisoformat(
        data["tips"][0]["created_at"]
    ).tzinfo is not None
    assert "writer@colby.edu" not in response.text
    assert "Secret Writer" not in response.text


@pytest.mark.parametrize(
    ("action", "before", "after"),
    (
        ("approve", TipStatus.PENDING, TipStatus.APPROVED),
        ("reject", TipStatus.PENDING, TipStatus.REJECTED),
        ("remove", TipStatus.APPROVED, TipStatus.REMOVED),
    ),
)
def test_admin_can_moderate_a_tip(
    app,
    admin_client,
    author_id,
    action,
    before,
    after,
):
    tip_id = add_tip(app, author_id, status=before)
    url = f"/api/v1/admin/tips/{tip_id}/{action}"

    response = admin_client.post(url)

    assert response.status_code == 200
    assert response.get_json() == {
        "tip": {"id": tip_id, "status": after.value},
        "message": f"The tip was {after.value}.",
    }

    with app.app_context():
        tip = db.session.get(PlaceTip, tip_id)

        assert tip.status is after
        assert tip.reviewed_at is not None

    assert admin_client.post(url).status_code == 409


@pytest.mark.parametrize("action", ("approve", "reject", "remove"))
def test_unknown_tip_is_not_found(admin_client, action):
    response = admin_client.post(f"/api/v1/admin/tips/999/{action}")

    assert response.status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    (
        ("get", "pending"),
        ("post", "1/approve"),
        ("post", "1/reject"),
        ("post", "1/remove"),
    ),
)
def test_moderation_is_for_admins_only(
    app,
    client,
    author_id,
    method,
    path,
):
    send = getattr(client, method)

    assert send(f"/api/v1/admin/tips/{path}").status_code == 401

    sign_in(client, author_id)

    assert send(f"/api/v1/admin/tips/{path}").status_code == 403


def test_dashboard_shows_the_tip_review_only_to_admins(
    app,
    client,
    author_id,
):
    app.config["ADMIN_EMAILS"] = {ADMIN_EMAIL}
    sign_in(client, author_id)

    assert "data-tip-review-list" not in client.get("/dashboard").text

    sign_in(client, add_user(app, ADMIN_EMAIL))

    assert "data-tip-review-list" in client.get("/dashboard").text


def test_only_admins_can_remove_tips_on_the_dashboard(
    admin_client,
    signed_in_client,
):
    marker = "data-can-remove-tips"

    assert marker in admin_client.get("/dashboard").text
    assert marker not in signed_in_client.get("/dashboard").text


def test_place_names_are_looked_up_live_for_review(
    app,
    admin_client,
    author_id,
):
    requested = []

    class Provider:
        def get_place(self, place_id):
            requested.append(place_id)

            if place_id == "gone":
                raise PlacesProviderError("Not found.")

            return {"id": place_id, "name": "Corner Cafe"}

    app.extensions["places_provider"] = Provider()
    second_author = add_user(app, "second@colby.edu")

    add_tip(app, author_id)
    add_tip(app, second_author)
    add_tip(app, author_id, place_id="gone")
    add_tip(app, author_id, place_id="../unsafe")

    data = admin_client.get("/api/v1/admin/tips/pending").get_json()

    assert [tip["place_name"] for tip in data["tips"]] == [
        "Corner Cafe",
        "Corner Cafe",
        None,
        None,
    ]
    assert sorted(requested) == ["gone", "place-1"]


def test_review_looks_up_a_limited_number_of_places(
    app,
    admin_client,
    author_id,
):
    requested = []

    class Provider:
        def get_place(self, place_id):
            requested.append(place_id)

            return {"id": place_id, "name": "Corner Cafe"}

    app.extensions["places_provider"] = Provider()

    for number in range(22):
        add_tip(app, author_id, place_id=f"place-{number}")

    data = admin_client.get("/api/v1/admin/tips/pending").get_json()

    assert data["tip_count"] == 22
    assert len(requested) == 20
