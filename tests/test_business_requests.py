"""What a person can do to ask for a business."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.businesses.requests import MAX_OPEN_REQUESTS, REQUEST_RETENTION
from app.extensions import db
from app.models import BusinessRequest
from app.services.usage_service import UsageService
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_business, add_user
from tests.test_demand_api import add_community


MINE = "/api/v1/me/business-requests"


@pytest.fixture()
def town(app):
    with app.app_context():
        for name in ("ada", "ben", "admin", "second", "owner"):
            add_user(name)

        app.config["ADMIN_EMAILS"] = {
            "admin@demo.invalid",
            "second@demo.invalid",
        }
        area = add_community("Town", is_synthetic=True)
        real = add_community("Real town")
        ids = {
            "area": area,
            "real": real,
            "free": add_business(area, "Free Diner"),
            "owned": add_business(area, "Owned Diner"),
            "closed": add_business(area, "Closed Diner", status="closed"),
            "real_shop": add_business(real, "Real Diner", is_synthetic=False),
        }
        add_member(ids["owned"], "owner@demo.invalid", Role.OWNER)
        yield ids


@pytest.fixture()
def ada(app, town):
    return sign_in(app, "ada")


@pytest.fixture()
def ben(app, town):
    return sign_in(app, "ben")


def claim(client, business_id, **values):
    return client.post(
        MINE,
        json={
            "request_id": str(uuid4()),
            "business_id": business_id,
            **values,
        },
    )


def register(client, area, name="New Diner", **values):
    return client.post(
        MINE,
        json={
            "request_id": str(uuid4()),
            "community_id": area,
            "name": name,
            "address": "1 Main Street",
            **values,
        },
    )


def number_of(response):
    assert response.status_code == 201, response.json

    return response.json["request"]["id"]


def read(number):
    db.session.expire_all()

    return db.session.get(BusinessRequest, number)


def test_only_the_person_sees_a_request(app, ada, ben, town):
    number = number_of(claim(ada, town["free"], message="I run it"))
    [item] = ada.get(MINE).json["requests"]

    assert item["state"] == "waiting"
    assert item.keys() == {
        "id",
        "name",
        "address",
        "is_new",
        "state",
        "can_enter_code",
        "reason",
        "business_id",
        "created_at",
    }
    assert item["business_id"] is None
    assert ben.get(MINE).json["requests"] == []

    for path in (number, 999, 2**31, 2**80):
        assert ben.post(f"{MINE}/{path}/withdraw").json == NOT_FOUND

    assert read(number).state == "waiting"
    guest = app.test_client()
    assert guest.get(MINE).status_code == 401
    assert guest.post(MINE, json={}).status_code == 401
    # Asking gives no rights.
    members = ada.get(f"{ROUTES}{town['free']}/members")
    assert members.json == NOT_FOUND


def test_what_can_not_be_claimed(ada, town):
    for name in ("owned", "closed", "real_shop"):
        assert claim(ada, town[name]).status_code == 409, name

    assert claim(ada, 999).status_code == 409
    assert register(ada, town["real"]).status_code == 409
    assert register(ada, 999).status_code == 409
    # Not a second entry beside the one with an owner.
    copy = register(ada, town["area"], "owned DINER")
    assert copy.status_code == 409
    assert db.session.scalars(db.select(BusinessRequest)).all() == []


def test_the_same_request_at_once(app, town):
    body = {"request_id": str(uuid4()), "business_id": town["free"]}
    responses = at_once(
        app, 6, lambda client, _: client.post(MINE, json=body), ["ada"] * 6
    )

    assert sorted(item.status_code for item in responses) == [200] * 5 + [201]
    assert len({item.json["request"]["id"] for item in responses}) == 1


def test_withdrawing_is_final(ada, town):
    number = number_of(claim(ada, town["free"]))

    for _ in range(2):  # Safe to repeat.
        response = ada.post(f"{MINE}/{number}/withdraw")
        assert response.json["request"]["state"] == "withdrawn"

    assert read(number).closed_at
    assert claim(ada, town["free"]).status_code == 201


def test_open_requests_have_a_limit(ada, town):
    first = number_of(claim(ada, town["free"]))
    assert claim(ada, town["free"]).status_code == 409

    for index in range(MAX_OPEN_REQUESTS - 1):
        number_of(register(ada, town["area"], f"Diner {index}"))

    assert register(ada, town["area"], "One more").status_code == 409
    ada.post(f"{MINE}/{first}/withdraw")
    assert register(ada, town["area"], "One more").status_code == 201


@pytest.mark.parametrize(
    "values",
    [
        {"request_id": "x"},
        {"name": " "},
        {"name": "x" * 121},
        {"address": None},
        {"address": 5},
        {"message": "x" * 501},
        {"community_id": True},
        {"community_id": 2**31},
    ],
)
def test_wrong_values_are_refused(ada, town, values):
    assert register(ada, town["area"], **values).status_code == 400


def test_matches_stay_in_the_area_and_kind(ada, town):
    def find(name, area=town["area"]):
        response = ada.get(
            f"{MINE}/matches",
            query_string={"name": name, "community_id": area},
        )
        assert response.headers["Cache-Control"] == "private, no-store"

        return [
            (item["name"], item["has_owner"])
            for item in response.json["businesses"]
        ]

    assert find("diner") == [("Free Diner", False), ("Owned Diner", True)]
    assert find("%") == find("diner", town["real"]) == []
    assert ada.get(f"{MINE}/matches?name=x").status_code == 400


def test_closed_requests_are_deleted_later(ada, town):
    old, recent, waiting = (
        number_of(register(ada, town["area"], name)) for name in "abc"
    )
    now = datetime.now(timezone.utc)

    for number, age in ((old, 1), (recent, -1)):
        item = read(number)
        item.state = "withdrawn"
        item.closed_at = now - REQUEST_RETENTION - timedelta(days=age)
        db.session.commit()

    UsageService.delete_everything_expired()
    db.session.expire_all()

    assert set(db.session.scalars(db.select(BusinessRequest.id))) == {
        recent,
        waiting,
    }


def test_the_database_wants_a_confirmed_request(ada, town):
    number_of(claim(ada, town["free"]))

    with pytest.raises(
        IntegrityError, match="ck_business_requests_confirmed"
    ):
        db.session.execute(
            db.update(BusinessRequest).values(
                state="approved", closed_at=db.func.now()
            )
        )

    db.session.rollback()
