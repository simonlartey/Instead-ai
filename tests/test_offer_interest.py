"""Asking people if they would want an offer, and what stays private."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import (
    Business,
    BusinessChange,
    ConsumerRequest,
    LimitedOffer,
    MessageAgreement,
    OfferInterest,
    User,
)
from app.offers import agreement
from app.offers.agreement import wants_messages
from app.offers.interest import (
    INTEREST_RETENTION,
    delete_old_interest,
    list_for,
    say_yes,
)
from app.offers.service import OfferNotFoundError
from tests.test_business_access import sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_user
from tests.test_demand_api import add_community
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import (  # noqa: F401
    add,
    body,
    owner,
    path,
    real,
)
from tests.test_offer_steps import step
from tests.test_opportunity_api import load, shop  # noqa: F401


MINE = "/api/v1/me/offers"
AGREEMENT = "/api/v1/me/messages/agreement"


def ask_for(name, community, **values):
    """Add a person, with a request like the need of the offer."""

    if db.session.scalar(
        db.select(User).filter_by(email=f"{name}@demo.invalid")
    ) is None:
        add_user(name)

    user = db.session.scalar(
        db.select(User).filter_by(email=f"{name}@demo.invalid")
    )
    db.session.add(
        ConsumerRequest(
            user_id=user.id,
            community_id=community,
            **{
                "category": "meals",
                "budget_cents": 2000,
                "time_window": "evening",
                "needs": [],
                "created_at": datetime.now(timezone.utc),
                **values,
            },
        )
    )
    db.session.commit()

    return user.id


@pytest.fixture()
def people(area, app):  # noqa: F811
    names = [f"person{number}" for number in range(12)]

    for name in names:
        ask_for(name, area.id)

    return names


@pytest.fixture()
def offer(owner, path, add):  # noqa: F811
    """An offer that waits for 10 people."""

    draft = add(interest_goal=10).json["offer"]

    return step(owner, path, draft, "submit").json["offer"]


def interest(offer):
    return f"{MINE}/{offer['id']}/interest"


def read(client, path):  # noqa: F811
    [offer] = client.get(path).json["offers"]

    return offer


def count():
    return db.session.scalar(db.select(db.func.count(OfferInterest.user_id)))


# Saying yes


def test_a_person_says_yes_and_takes_it_back(app, offer, people):
    client = sign_in(app, people[0])
    response = client.get(MINE)
    [asked] = response.json["offers"]

    assert response.headers["Cache-Control"] == "private, no-store"
    assert (asked["id"], asked["said_yes"]) == (offer["id"], False)
    # What only the business knows is not in the answer.
    assert set(asked) == {
        "id", "business", "is_synthetic", "title", "details", "price_cents",
        "need", "is_published", "last_day", "latitude", "longitude",
        "said_yes", "time_zone", "is_full", "claim",
    }

    for _ in range(2):
        assert client.put(interest(offer)).json == {"said_yes": True}
        assert count() == 1

    assert client.get(MINE).json["offers"][0]["said_yes"]

    for _ in range(2):
        assert client.delete(interest(offer)).json == {"said_yes": False}
        assert count() == 0


def test_the_last_yes_makes_it_ready(app, owner, path, offer, people):  # noqa: F811
    seen = []

    for name in people[:10]:
        assert read(owner, path)["state"] == "collecting"
        sign_in(app, name).put(interest(offer))
        seen.append(read(owner, path)["interested_at_least"])

    found = read(owner, path)
    assert seen == [None] * 4 + [5] * 5 + [10]
    assert (found["state"], found["version"]) == ("ready", 3)

    change = db.session.scalars(
        db.select(BusinessChange).order_by(BusinessChange.id.desc())
    ).first()
    assert change.after == {"state": "ready", "action": "goal_reached"}
    assert change.user_id is None

    # One more still helps the business, and one less is seen by it.
    for name in people[10:]:
        assert sign_in(app, name).put(interest(offer)).status_code == 200

    for name in people[:3]:
        sign_in(app, name).delete(interest(offer))

    found = read(owner, path)
    assert (found["state"], found["interested_at_least"]) == ("ready", 5)
    assert step(owner, path, found, "publish").status_code == 200


def test_nobody_is_asked_before_and_after(app, owner, path, add, people):  # noqa: F811
    client = sign_in(app, people[0])
    offer = add(interest_goal=10).json["offer"]
    assert client.get(MINE).json["offers"] == []
    assert client.put(interest(offer)).status_code == 404

    offer = step(owner, path, offer, "submit").json["offer"]
    client.put(interest(offer))
    step(owner, path, offer, "cancel")
    assert client.get(MINE).json["offers"] == []
    assert client.put(interest(offer)).status_code == 404
    # Taking it back is always possible.
    assert client.delete(interest(offer)).status_code == 200
    assert count() == 0


def test_a_published_offer_is_listed_until_its_last_day(app, owner, path, add, people):  # noqa: F811, E501
    client = sign_in(app, people[0])
    offer = step(owner, path, add().json["offer"], "submit").json["offer"]
    assert not client.get(MINE).json["offers"][0]["is_published"]

    offer = step(owner, path, offer, "publish").json["offer"]
    [shown] = client.get(MINE).json["offers"]
    end = datetime.fromisoformat(offer["ends_at"])
    local = end.astimezone(ZoneInfo("America/New_York")).date()
    assert shown["is_published"]
    assert shown["last_day"] == (local - timedelta(days=1)).isoformat()
    # It is too late to ask for it. Claiming is something else.
    assert client.put(interest(offer)).status_code == 404

    user = db.session.scalar(
        db.select(User.id).filter_by(email="person0@demo.invalid")
    )
    assert list_for(user, end - timedelta(seconds=1))
    assert not list_for(user, end)


def test_the_time_to_ask_runs_out(area, offer, people):  # noqa: F811
    user = db.session.scalar(
        db.select(User.id).filter_by(email="person0@demo.invalid")
    )
    end = datetime.fromisoformat(offer["collects_until"])
    db.session.execute(
        db.update(ConsumerRequest).values(created_at=end - timedelta(days=1))
    )
    db.session.commit()

    assert list_for(user, end - timedelta(seconds=1))
    assert not list_for(user, end)

    with pytest.raises(OfferNotFoundError):
        say_yes(user, offer["id"], end)


# Who is asked


@pytest.mark.parametrize(
    "values, is_asked",
    [
        ({}, True),
        ({"budget_cents": None, "time_window": None}, True),
        ({"budget_cents": 1000}, True),
        ({"time_window": "morning"}, False),
        ({"category": "coffee"}, False),
        ({"needs": ["quiet"]}, False),
        ({"status": "cancelled"}, False),
        ({"created_at": datetime.now(timezone.utc) - timedelta(days=30)},
         False),
    ],
)
def test_only_a_request_that_fits(app, area, offer, values, is_asked):  # noqa: F811
    ask_for("guest", area.id, **values)
    client = sign_in(app, "guest")

    assert bool(client.get(MINE).json["offers"]) == is_asked
    assert client.put(interest(offer)).status_code == (
        200 if is_asked else 404
    )
    assert count() == is_asked


def test_an_offer_above_the_budget_is_not_shown(app, area, offer):  # noqa: F811
    ask_for("guest", area.id, budget_cents=1000)
    db.session.execute(db.update(LimitedOffer).values(price_cents=1001))
    db.session.commit()

    assert sign_in(app, "guest").get(MINE).json["offers"] == []


def test_people_of_another_town_are_not_asked(app, offer):
    ask_for("guest", add_community("Elsewhere", is_synthetic=True))
    client = sign_in(app, "guest")

    assert client.get(MINE).json["offers"] == []
    assert client.put(interest(offer)).status_code == 404


def test_the_people_of_a_business_do_not_help_it(app, area, shop, offer):  # noqa: F811
    ask_for("owner", area.id)
    ask_for("helper", area.id)
    add_member(shop, "helper@demo.invalid", Role.STAFF)

    for name in ("owner", "helper"):
        client = sign_in(app, name)
        assert client.get(MINE).json["offers"] == []
        assert client.put(interest(offer)).status_code == 404


def test_a_yes_outlives_the_request(app, area, offer):  # noqa: F811
    ask_for("guest", area.id)
    client = sign_in(app, "guest")
    client.put(interest(offer))
    db.session.execute(db.update(ConsumerRequest).values(status="ended"))
    db.session.commit()

    assert client.get(MINE).json["offers"][0]["said_yes"]


def test_a_real_person_never_counts_for_an_invented_offer(area, offer):  # noqa: F811
    db.session.add(
        OfferInterest(
            offer_id=offer["id"],
            user_id=add_user("real", is_synthetic=False),
            is_synthetic=True,
        )
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_nothing_without_an_account(app, offer):
    client = app.test_client()

    assert client.get(MINE).status_code == 401
    assert client.put(interest(offer)).status_code == 401
    assert client.delete(interest(offer)).status_code == 401
    assert client.get(AGREEMENT).status_code == 401
    assert client.put(AGREEMENT, json={"allowed": True}).status_code == 401


def test_old_answers_are_deleted(app, offer, people):
    sign_in(app, people[0]).put(interest(offer))
    now = datetime.now(timezone.utc)
    delete_old_interest(now + INTEREST_RETENTION - timedelta(days=1))
    assert count() == 1

    delete_old_interest(now + INTEREST_RETENTION + timedelta(days=1))
    assert count() == 0


# At the same time


def test_everybody_at_once_makes_it_ready_once(
    app, owner, path, offer, people  # noqa: F811
):
    answers = at_once(
        app, 12, lambda client, _: client.put(interest(offer)), people
    )
    found = read(owner, path)

    assert {answer.status_code for answer in answers} == {200}
    assert count() == 12
    assert (found["state"], found["version"]) == ("ready", 3)
    assert len([
        change
        for change in db.session.scalars(db.select(BusinessChange))
        if (change.after or {}).get("action") == "goal_reached"
    ]) == 1


def test_one_person_at_once_counts_once(app, offer, people):
    answers = at_once(
        app, 8, lambda client, _: client.put(interest(offer)), people[:1] * 8
    )

    assert {answer.status_code for answer in answers} == {200}
    assert count() == 1


def test_a_yes_that_was_taken_back_does_not_count(
    app, owner, path, offer, people  # noqa: F811
):
    for name in people[:5]:
        sign_in(app, name).put(interest(offer))

    at_once(
        app,
        9,
        lambda client, index: (
            client.delete if index < 5 else client.put
        )(interest(offer)),
        people[:9],
    )

    assert count() == 4
    assert read(owner, path)["state"] == "collecting"


def test_an_offer_that_is_cancelled_never_gets_ready(
    app, owner, path, offer, people  # noqa: F811
):
    for name in people[:9]:
        sign_in(app, name).put(interest(offer))

    answers = at_once(
        app,
        4,
        lambda client, index: (
            step(client, path, offer, "cancel")
            if index == 0
            else client.put(interest(offer))
        ),
        ["owner", *people[9:12]],
    )
    stored = db.session.get_one(LimitedOffer, offer["id"])
    db.session.refresh(stored)

    # Whoever was first decides. The other one is told.
    assert stored.state in ("cancelled", "ready")
    assert (answers[0].status_code == 200) == (stored.state == "cancelled")


# The agreement to get messages


def test_messages_are_off_at_first(app, area):  # noqa: F811
    user = ask_for("guest", area.id)
    client = sign_in(app, "guest")
    assert client.get(AGREEMENT).json == {"allowed": False}

    # Sharing demand is something else.
    client.put("/api/v1/me/consents", json={"demand_sharing": True})
    assert not wants_messages(user)

    for allowed in (True, True, False, False):
        assert client.put(AGREEMENT, json={"allowed": allowed}).json == {
            "allowed": allowed
        }
        assert wants_messages(user) == allowed

    assert client.put(AGREEMENT, json={"allowed": "yes"}).status_code == 400
    assert db.session.scalar(db.select(MessageAgreement)) is None


def test_a_new_text_needs_a_new_agreement(app, area, monkeypatch):  # noqa: F811
    user = ask_for("guest", area.id)
    client = sign_in(app, "guest")
    client.put(AGREEMENT, json={"allowed": True})
    monkeypatch.setattr(agreement, "MESSAGES_VERSION", 2)

    assert not wants_messages(user)
    client.put(AGREEMENT, json={"allowed": True})
    assert wants_messages(user)


def test_a_real_offer_asks_real_people(app, real):  # noqa: F811
    path, draft = real  # noqa: F811
    host = step(sign_in(app, "host"), path, draft, "submit").json["offer"]
    town = db.session.scalar(
        db.select(Business.community_id).where(~Business.is_synthetic)
    )
    add_user("guest", is_synthetic=False)
    ask_for("guest", town, time_window=None)
    client = sign_in(app, "guest")
    # Not before an admin has read it.
    assert client.get(MINE).json["offers"] == []

    sign_in(app, "admin").post(
        f"/api/v1/admin/offers/{host['id']}/approve", json={"version": 2}
    )
    assert client.put(interest(host)).status_code == 200
    assert not client.get(MINE).json["offers"][0]["is_synthetic"]
