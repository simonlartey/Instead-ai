import pytest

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
