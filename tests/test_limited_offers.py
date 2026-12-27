"""How a business writes an offer."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import (
    BusinessChange,
    BusinessLocation,
    LimitedOffer,
)
from app.offers import service
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_business, add_user
from tests.test_demand_api import add_community
from tests.test_gap_decisions import area, request  # noqa: F401
from tests.test_opportunity_api import load, rank, shop  # noqa: F401


FACTS = {
    "title": "Late $10 menu",
    "details": "A bowl and a drink, after 10 PM.",
    "price_cents": 1000,
    "capacity": 40,
    "interest_goal": None,
    "runs_days": 14,
}


@pytest.fixture()
def path(shop):  # noqa: F811
    return f"{ROUTES}{shop}/offers"


@pytest.fixture()
def owner(app, shop):  # noqa: F811
    return sign_in(app, "owner")


@pytest.fixture()
def body(area, load):  # noqa: F811
    """What a new draft for the first opportunity needs."""

    request(area, range(12))
    rank()

    return {
        **FACTS,
        "opportunity_id": load()["opportunities"][0]["id"],
        "location_id": db.session.scalar(db.select(BusinessLocation.id)),
    }


@pytest.fixture()
def add(owner, path, body):
    def add_draft(client=owner, **values):
        return client.post(
            path, json={**body, "request_id": str(uuid4()), **values}
        )

    return add_draft


def test_a_new_draft(owner, path, add, body):
    response = add()
    offer = response.json["offer"]

    assert response.status_code == 201
    assert offer["state"] == "draft"
    # What people asked for is copied from the opportunity.
    assert offer["need"]["price_label"] == "Up to $20"
    assert offer["need"]["time_window"] == "evening"

    changed = {**body, "title": "Late menu", "version": 1}
    response = owner.put(f"{path}/{offer['id']}", json=changed)
    offer = response.json["offer"]
    assert (offer["title"], offer["version"]) == ("Late menu", 2)
    assert owner.get(path).json["offers"] == [{**offer, "people": None}]

    # Somebody else still has the first version.
    response = owner.put(f"{path}/{offer['id']}", json=changed)
    assert response.status_code == 409

    changes = db.session.scalars(
        db.select(BusinessChange).order_by(BusinessChange.id)
    ).all()
    assert [item.action for item in changes] == [
        "limited_offer_added", "limited_offer_changed"
    ]
    assert changes[1].before["title"] == "Late $10 menu"


def test_the_same_request_adds_one_draft(owner, add):
    request_id = str(uuid4())
    first = add(request_id=request_id)
    second = add(request_id=request_id)

    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json == second.json
    assert add(request_id=request_id, capacity=1).status_code == 409


@pytest.mark.parametrize(
    "values",
    [
        {"title": " "},
        {"title": "x" * 81},
        {"title": 1},
        {"details": "a\x00b"},
        {"price_cents": -1},
        {"price_cents": 1.5},
        {"capacity": 0},
        {"capacity": True},
        {"capacity": 1001},
        # It would show how few people there are.
        {"interest_goal": 4},
        {"runs_days": 61},
        {"location_id": None},
        {"location_id": 999},
        {"opportunity_id": "x"},
        {"request_id": None},
    ],
)
def test_other_values_are_refused(add, values):
    response = add(**values)

    assert response.status_code == 400
    assert response.json["error"]["code"] == "invalid_offer"


def test_a_field_that_was_forgotten(owner, path, body):
    for name in body:
        rest = {key: value for key, value in body.items() if key != name}
        response = owner.post(path, json={**rest, "request_id": str(uuid4())})
        assert response.status_code == 400, name


def test_an_opportunity_of_another_area(add):
    assert add(opportunity_id=str(uuid4())).json == NOT_FOUND


def test_only_so_many_open_offers(add, monkeypatch):
    monkeypatch.setattr(service, "MAX_OPEN_OFFERS", 1)

    assert add().status_code == 201
    assert add().status_code == 409


def test_offers_of_another_business(app, area, path, add, body):  # noqa: F811
    offer = add().json["offer"]
    other = add_business(area.id, "Rival")
    add_user("rival")
    add_member(other, "rival@demo.invalid", Role.OWNER)
    rival = sign_in(app, "rival")
    own = f"{ROUTES}{other}/offers"

    # Neither through the other business nor through the own one.
    for place in (path, own):
        assert rival.put(
            f"{place}/{offer['id']}", json={**body, "version": 1}
        ).json == NOT_FOUND

    assert rival.get(path).json == NOT_FOUND
    assert rival.get(own).json["offers"] == []

    # A location of another business is not taken either.
    response = rival.post(own, json={**body, "request_id": str(uuid4())})
    assert response.status_code == 400
    assert "own locations" in response.json["error"]["message"]


# At the same time


def test_the_same_draft_at_the_same_time(app, path, body):
    data = {**body, "request_id": str(uuid4())}
    responses = at_once(
        app, 8, lambda client, _: client.post(path, json=data)
    )

    assert sorted(item.status_code for item in responses) == (
        [200] * 7 + [201]
    )
    assert len({item.json["offer"]["id"] for item in responses}) == 1


# The database itself


@pytest.fixture()
def real(app, path):
    """A draft of a real business, with its owner and an admin."""

    app.config["ADMIN_EMAILS"] = {"admin@demo.invalid"}
    town = add_community("Real town", is_synthetic=False)
    business = add_business(town, "Real Diner", is_synthetic=False)
    place = BusinessLocation(
        business_id=business, is_synthetic=False, latitude=44.5,
        longitude=-69.6,
    )
    db.session.add(place)
    db.session.flush()
    offer = LimitedOffer(
        business_id=business, is_synthetic=False, location_id=place.id,
        need_id=uuid4(), category="meals", week_part="weekdays", needs=[],
        **{**FACTS, "interest_goal": 11},
    )
    db.session.add(offer)

    for name in ("host", "admin"):
        add_user(name, is_synthetic=False)

    add_member(business, "host@demo.invalid", Role.OWNER)

    return f"{ROUTES}{business}/offers", {"id": offer.id, "version": 1}


@pytest.mark.parametrize(
    "values",
    [
        {"state": "open"},
        {"interest_goal": 10},
        {"is_synthetic": True},
        # No admin has read it.
        {"state": "ready"},
        {"state": "collecting", "reviewed_at": datetime.now(timezone.utc)},
        {"state": "published", "reviewed_at": datetime.now(timezone.utc)},
        {"title": " x"},
        {"capacity": 0},
    ],
)
def test_the_database_refuses(real, values):
    offer = db.session.get(LimitedOffer, real[1]["id"])

    for name, value in {"interest_goal": None, **values}.items():
        setattr(offer, name, value)

    with pytest.raises(IntegrityError):
        db.session.flush()

    db.session.rollback()


def test_the_database_keeps_a_location_with_its_business(add, real):
    offer = db.session.get(LimitedOffer, add().json["offer"]["id"])
    offer.location_id = db.session.get(
        LimitedOffer, real[1]["id"]
    ).location_id

    with pytest.raises(IntegrityError):
        db.session.flush()

    db.session.rollback()


def test_what_the_page_needs_to_write_an_offer(area, owner, path, shop):  # noqa: F811
    answer = owner.get(path).json
    locations = db.session.scalars(
        db.select(BusinessLocation.id).where(
            BusinessLocation.business_id == shop
        )
    )

    assert answer["location_ids"] == list(locations)
    assert answer["smallest_goal"] == area.minimum_group_size
    assert answer["time_zone"] == area.time_zone


def test_locations_of_others_are_not_listed(area, owner, path):  # noqa: F811
    before = owner.get(path).json["location_ids"]
    db.session.add(
        BusinessLocation(
            business_id=add_business(area.id, "Another Shop"),
            is_synthetic=True,
            latitude=44.5,
            longitude=-69.6,
        )
    )
    db.session.commit()

    assert owner.get(path).json["location_ids"] == before
