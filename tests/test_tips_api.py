from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import PlaceTip, TipStatus, User


TIP = {
    "place_id": "place-1",
    "place_name": "Corner Cafe",
    "text": "Ask for the student menu.",
}


def sign_in(
    app,
    client,
    email="writer@colby.edu",
    google_sub="google-writer",
):
    with app.app_context():
        user = User(
            email=email,
            display_name="Writer Name",
            google_sub=google_sub,
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    with client.session_transaction() as session:
        session["user_id"] = user_id

    return user_id


def submit(client, **overrides):
    return client.post("/api/v1/tips", json={**TIP, **overrides})


def test_student_tip_is_saved_as_pending(app, client):
    user_id = sign_in(app, client)

    response = submit(
        client,
        text="  Quiet upstairs.\r\n\n Good for studying.  ",
        status="approved",
    )

    assert response.status_code == 201
    assert response.get_json()["tip"]["status"] == "pending"

    with app.app_context():
        tip = db.session.scalars(db.select(PlaceTip)).one()

        assert tip.text == "Quiet upstairs. Good for studying."
        assert tip.status is TipStatus.PENDING
        assert tip.author_id == user_id
        assert (tip.place_id, tip.place_name) == (
            "place-1",
            "Corner Cafe",
        )


def test_signed_out_visitor_cannot_submit(client):
    assert submit(client).status_code == 401


@pytest.mark.parametrize(
    ("email", "google_sub"),
    (
        ("writer@colby.edu", None),
        ("writer@example.com", "google-writer"),
        ("writer@notcolby.edu", "google-writer"),
        ("writer@sub.colby.edu", "google-writer"),
        ("writer@colby.edu.example.com", "google-writer"),
    ),
)
def test_other_accounts_cannot_submit(
    app,
    client,
    email,
    google_sub,
):
    sign_in(app, client, email, google_sub)

    assert submit(client).status_code == 403


def test_email_domain_can_be_configured(app, client):
    app.config["TIP_EMAIL_DOMAIN"] = "example.edu"
    sign_in(app, client, "writer@example.edu")

    assert submit(client).status_code == 201


def test_no_one_can_submit_when_the_domain_is_blank(app, client):
    app.config["TIP_EMAIL_DOMAIN"] = ""
    sign_in(app, client)

    assert submit(client).status_code == 403


@pytest.mark.parametrize(
    "overrides",
    (
        {"text": None},
        {"text": 5},
        {"text": " \n "},
        {"text": "x" * 281},
        {"text": "null\x00byte"},
        {"text": "tab\tinside"},
        {"text": "broken \ud83d character"},
        {"place_id": ""},
        {"place_id": "x" * 256},
        {"place_name": None},
        {"place_name": "x" * 201},
    ),
)
def test_invalid_tips_are_rejected(app, client, overrides):
    sign_in(app, client)

    response = submit(client, **overrides)

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_tip"


def test_body_must_be_a_json_object(app, client):
    sign_in(app, client)

    assert client.post("/api/v1/tips", json=[]).status_code == 400
    assert client.post("/api/v1/tips", data="x").status_code == 400


def test_longest_tip_is_accepted(app, client):
    sign_in(app, client)

    assert submit(client, text="é" * 280).status_code == 201


def test_second_tip_for_the_same_place_is_refused(app, client):
    sign_in(app, client)

    assert submit(client).status_code == 201
    assert submit(client).status_code == 409
    assert submit(client, place_id="place-2").status_code == 201


def test_student_can_try_again_after_a_rejection(app, client):
    sign_in(app, client)
    submit(client)

    with app.app_context():
        tip = db.session.scalars(db.select(PlaceTip)).one()
        tip.status = TipStatus.REJECTED
        db.session.commit()

    assert submit(client).status_code == 201


def test_submissions_are_limited_per_day(app, client):
    sign_in(app, client)

    for number in range(10):
        assert submit(
            client,
            place_id=f"place-{number}",
        ).status_code == 201

    assert submit(client, place_id="place-11").status_code == 429


def look_up(client, place_ids):
    return client.post(
        "/api/v1/tips/lookup",
        json={"place_ids": place_ids},
    )


def add_tips(app, *tips):
    """Add tips oldest first, each by a different writer."""

    start = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with app.app_context():
        for number, (place_id, text, status) in enumerate(tips):
            user = User(
                email=f"writer{number}@colby.edu",
                display_name="Secret Writer",
            )
            db.session.add(user)
            db.session.flush()
            db.session.add(
                PlaceTip(
                    place_id=place_id,
                    place_name="Corner Cafe",
                    author_id=user.id,
                    text=text,
                    status=status,
                    created_at=start + timedelta(days=number),
                )
            )

        db.session.commit()


def test_lookup_returns_approved_tips_newest_first(
    app,
    signed_in_client,
):
    add_tips(
        app,
        ("place-1", "Older", TipStatus.APPROVED),
        ("place-1", "Newer", TipStatus.APPROVED),
        ("place-1", "Waiting", TipStatus.PENDING),
        ("place-1", "Rejected", TipStatus.REJECTED),
        ("place-1", "Removed", TipStatus.REMOVED),
        ("place-3", "Not asked for", TipStatus.APPROVED),
    )

    response = look_up(
        signed_in_client,
        ["place-1", "place-2", "place-1"],
    )

    assert response.status_code == 200

    tips = response.get_json()["tips"]

    assert set(tips) == {"place-1", "place-2"}
    assert [tip["text"] for tip in tips["place-1"]] == [
        "Newer",
        "Older",
    ]
    assert tips["place-2"] == []


def test_lookup_never_identifies_the_writer(app, signed_in_client):
    add_tips(app, ("place-1", "A tip", TipStatus.APPROVED))

    response = look_up(signed_in_client, ["place-1"])

    assert set(response.get_json()["tips"]["place-1"][0]) == {
        "id",
        "text",
    }
    assert "Secret Writer" not in response.text
    assert "colby.edu" not in response.text


def test_lookup_uses_one_query_for_all_places(app, signed_in_client):
    place_ids = [f"place-{number}" for number in range(20)]
    add_tips(
        app,
        *((place_id, "A tip", TipStatus.APPROVED)
          for place_id in place_ids),
    )
    queries = []

    def record_query(connection, cursor, statement, *args):
        if "place_tips" in statement:
            queries.append(statement)

    with app.app_context():
        engine = db.engine

    event.listen(engine, "before_cursor_execute", record_query)

    try:
        response = look_up(signed_in_client, place_ids)
    finally:
        event.remove(engine, "before_cursor_execute", record_query)

    assert len(response.get_json()["tips"]) == 20
    assert len(queries) == 1


@pytest.mark.parametrize(
    "place_ids",
    (
        None,
        [],
        "place-1",
        [5],
        [""],
        ["x" * 256],
        [f"place-{number}" for number in range(21)],
    ),
)
def test_invalid_lookups_are_rejected(signed_in_client, place_ids):
    assert look_up(signed_in_client, place_ids).status_code == 400


def test_lookup_requires_sign_in(client):
    assert look_up(client, ["place-1"]).status_code == 401


def test_dashboard_shows_the_tip_form_only_to_students(app, client):
    user_id = sign_in(app, client)
    html = client.get("/dashboard").text

    assert "From Colby students" in html
    assert "data-place-tip-form" in html

    with app.app_context():
        db.session.get(User, user_id).google_sub = None
        db.session.commit()

    html = client.get("/dashboard").text

    assert "From Colby students" in html
    assert "data-place-tip-form" not in html


def test_tip_text_is_never_rendered_as_html(client):
    script = client.get("/static/js/dashboard.js").text
    start = script.index("const renderTipCounts")
    end = script.index("const updatePlaceDetails")
    tips_script = script[start:end]

    assert "item.textContent = tip.text" in tips_script
    assert "innerHTML" not in tips_script


def test_privacy_page_explains_tips(client):
    html = client.get("/privacy").text

    assert 'id="tips"' in html
    assert "the account that wrote it" in html
