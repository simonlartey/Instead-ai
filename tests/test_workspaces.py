"""Where people start after sign-in, and what is remembered for that."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member, remove_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import Business, User, WorkspaceChoice
from app.routes.portal import find_start
from tests.test_business_access import NOT_FOUND, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_business, places  # noqa: F401
from tests.test_demand_api import add_community
from tests.test_google_oauth import FakeResponse, send_authorized_signal
from tests.test_portal import built  # noqa: F401


HERE = "/api/v1/me/workspace"
MINE = "/api/v1/me/businesses"


def id_of(name):
    return db.session.scalar(
        db.select(User.id).filter_by(email=f"{name}@demo.invalid")
    )


def start(app, name):
    """Where this person goes after sign-in."""

    db.session.expire_all()

    with app.test_request_context():
        return find_start(id_of(name))


def go_to(app, name, business_id):
    return sign_in(app, name).put(HERE, json={"business_id": business_id})


def choices():
    db.session.expire_all()

    return db.session.scalars(db.select(WorkspaceChoice)).all()


# The start


@pytest.mark.parametrize(
    ("name", "page"),
    [
        ("owner", "/business"),
        ("manager", "/business"),
        ("staff", "/business"),
        ("nobody", "/dashboard"),
    ],
)
def test_the_first_start_follows_the_membership(
    app, places, built, name, page
):
    assert start(app, name) == page


def test_google_sign_in_leads_there(app, built):
    def sign_in_with_google():
        answer, session = send_authorized_signal(
            app,
            token={"access_token": "token"},
            response=FakeResponse(
                payload={
                    "sub": "owner-1",
                    "email": "shop@example.com",
                    "email_verified": True,
                    "name": "Shop Owner",
                }
            ),
        )

        return answer.headers["Location"], session["user_id"]

    page, user_id = sign_in_with_google()
    assert page.endswith("/dashboard")

    with app.app_context():
        shop = add_business(add_community(), "Shop", is_synthetic=False)
        add_member(shop, "shop@example.com", Role.OWNER)

    page, same_id = sign_in_with_google()
    assert page.endswith("/business")
    assert same_id == user_id


def test_the_last_workspace_is_next(app, places, built):
    assert go_to(app, "owner", None).status_code == 204
    assert start(app, "owner") == "/dashboard"
    assert go_to(app, "owner", places["one"]).status_code == 204
    assert start(app, "owner") == "/business"
    assert len(choices()) == 1


def test_the_way_back_leads_to_the_same_business(app, places, built):
    go_to(app, "owner", places["one"])
    go_to(app, "owner", None)

    assert start(app, "owner") == "/dashboard"
    answer = sign_in(app, "owner").get(MINE)
    assert answer.json["last_business_id"] == places["one"]


def test_somebody_who_joins_later_starts_in_the_business(app, places, built):
    # Using the dashboard before is no choice against a business.
    assert go_to(app, "nobody", None).status_code == 204
    assert choices() == []
    add_member(places["one"], "nobody@demo.invalid", Role.STAFF)

    assert start(app, "nobody") == "/business"


def test_who_leaves_starts_on_the_dashboard(app, places, built):
    go_to(app, "staff", places["one"])
    remove_member(places["one"], "staff@demo.invalid")

    assert choices() == []
    assert start(app, "staff") == "/dashboard"


def test_the_owner_page_removes_the_memory_too(app, places, built):
    """That page has the role that may not even read the table."""

    go_to(app, "staff", places["one"])
    answer = sign_in(app, "owner").delete(
        f"/api/v1/businesses/{places['one']}/members/{id_of('staff')}"
        "?seen_role=staff"
    )

    assert answer.status_code in (200, 204), answer.json
    assert choices() == []


def test_a_closed_business_is_no_start(app, places, built):
    go_to(app, "owner", places["one"])
    db.session.get(Business, places["one"]).status = "closed"
    db.session.commit()

    assert start(app, "owner") == "/dashboard"
    assert sign_in(app, "owner").get(MINE).json["last_business_id"] is None


def test_without_a_built_portal_all_start_on_the_dashboard(
    app, places, tmp_path, monkeypatch
):
    monkeypatch.setattr(app, "static_folder", str(tmp_path))

    assert start(app, "owner") == "/dashboard"


# What may be remembered


def test_only_an_own_business_is_remembered(app, places):
    for business_id in (places["two"], places["far"], 999, 0, -1, 2**80):
        answer = go_to(app, "owner", business_id)
        assert (answer.status_code, answer.json) == (404, NOT_FOUND)

    assert go_to(app, "nobody", places["one"]).json == NOT_FOUND
    assert choices() == []


def test_the_database_refuses_another_business(app, places):
    with pytest.raises(IntegrityError, match="fk_workspace_choices_member"):
        db.session.execute(
            text(
                "INSERT INTO workspace_choices"
                " VALUES (:user, false, :business)"
            ),
            {"user": id_of("owner"), "business": places["two"]},
        )

    db.session.rollback()


def test_the_memory_gives_no_rights(app, places):
    client = sign_in(app, "staff")
    client.put(HERE, json={"business_id": places["one"]})
    path = f"/api/v1/businesses/{places['one']}"

    assert client.get(f"{path}/opportunities").json == NOT_FOUND
    assert client.get(f"{path}/members").json == NOT_FOUND


@pytest.mark.parametrize(
    "body", [None, [], {}, {"business_id": "1"}, {"business_id": True}]
)
def test_wrong_values_are_refused(app, places, body):
    answer = sign_in(app, "owner").put(HERE, json=body)

    assert answer.status_code == 400


def test_signed_out_people_have_no_workspace(app, places):
    client = app.test_client()

    assert client.put(HERE, json={"business_id": None}).status_code == 401
    assert client.get(MINE).status_code == 401


def test_two_tabs_at_once_leave_one_choice(app, places):
    add_member(places["two"], "owner@demo.invalid", Role.MANAGER)
    db.session.rollback()
    ids = [places["one"], places["two"], None] * 2
    answers = at_once(
        app,
        6,
        lambda client, index: client.put(
            HERE, json={"business_id": ids[index]}
        ),
    )

    assert {item.status_code for item in answers} == {204}
    assert len(choices()) == 1


def test_the_list_names_the_last_business_and_the_account(app, places):
    client = sign_in(app, "owner")
    assert client.get(MINE).json["last_business_id"] is None
    client.put(HERE, json={"business_id": places["one"]})
    answer = client.get(MINE)

    assert answer.json["last_business_id"] == places["one"]
    assert answer.json["account"] == {
        "name": "owner",
        "email": "owner@demo.invalid",
    }
    assert answer.headers["Cache-Control"] == "private, no-store"
