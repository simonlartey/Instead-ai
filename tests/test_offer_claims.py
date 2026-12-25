"""Claiming a place: who may, how long it is kept, and never too many."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import (
    Business,
    ConsumerRequest,
    LimitedOffer,
    OfferClaim,
    User,
)
from app.offers.claims import (
    CLAIM_RETENTION,
    HOLD,
    ClaimRefusedError,
    cancel_claim,
    claim_place,
    count_taken,
    delete_old_claims,
    list_held,
)
from app.offers.service import OfferNotFoundError
from tests.test_business_access import sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_user
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_interest import MINE, ask_for, people, read  # noqa: F401
from tests.test_offer_steps import step
from tests.test_opportunity_api import load, shop  # noqa: F401


def publish(owner, path, add, **facts):  # noqa: F811
    offer = step(owner, path, add(**facts).json["offer"], "submit")

    return step(owner, path, offer.json["offer"], "publish").json["offer"]


@pytest.fixture()
def offer(owner, path, add):  # noqa: F811
    """A published offer with 10 places."""

    return publish(owner, path, add, capacity=10)


def claim(client, offer, request_id=None):
    return client.post(
        f"{MINE}/{offer['id']}/claims",
        json={"request_id": str(request_id or uuid4())},
    )


def cancel(client, answer):
    claim_id = answer.json["claim"]["id"]

    return client.post(f"/api/v1/me/claims/{claim_id}/cancel")


def find_user(name):
    return db.session.scalar(
        db.select(User.id).filter_by(email=f"{name}@demo.invalid")
    )


def states():
    db.session.expire_all()

    return sorted(db.session.scalars(db.select(OfferClaim.state)))


# One person


def test_a_person_claims_a_place_and_gives_it_back(app, owner, path, offer, people):  # noqa: F811, E501
    client = sign_in(app, people[0])
    [shown] = client.get(MINE).json["offers"]
    assert (shown["claim"], shown["is_full"]) == (None, False)

    answer = claim(client, offer)
    assert answer.status_code == 201
    assert answer.headers["Cache-Control"] == "private, no-store"
    held = answer.json["claim"]
    assert held["state"] == "held"
    assert client.get(MINE).json["offers"][0]["claim"] == held
    assert read(owner, path)["places_taken"] == 1

    # Another click gives the same place.
    again = claim(client, offer)
    assert (again.status_code, again.json) == (200, answer.json)

    for _ in range(2):
        gone = cancel(client, answer)
        assert (gone.status_code, gone.json["claim"]["state"]) == (
            200, "cancelled"
        )

    assert client.get(MINE).json["offers"][0]["claim"] is None
    assert read(owner, path)["places_taken"] == 0


def test_a_late_retry_does_not_claim_again(app, offer, people):  # noqa: F811
    client = sign_in(app, people[0])
    request_id = uuid4()
    first = claim(client, offer, request_id)
    cancel(client, first)
    late = claim(client, offer, request_id)

    assert late.status_code == 200
    assert late.json["claim"]["state"] == "cancelled"
    assert claim(client, offer).status_code == 201


def test_nobody_claims_again_and_again(app, offer, people):  # noqa: F811
    client = sign_in(app, people[0])

    for _ in range(3):
        cancel(client, claim(client, offer))

    assert claim(client, offer).status_code == 409


def test_a_full_offer(app, owner, path, add, people):  # noqa: F811
    offer = publish(owner, path, add, capacity=1)
    first, second = (sign_in(app, name) for name in people[:2])
    held = claim(first, offer)
    refused = claim(second, offer)

    assert refused.status_code == 409
    assert "taken" in refused.json["error"]["message"]
    assert second.get(MINE).json["offers"][0]["is_full"]
    # The person who has it still gets their own.
    assert claim(first, offer).status_code == 200

    cancel(first, held)
    assert claim(second, offer).status_code == 201


# The time runs out


def test_a_place_is_free_again_after_its_time(owner, path, add, people):  # noqa: F811, E501
    offer = publish(owner, path, add, capacity=1)
    first, second = (find_user(name) for name in people[:2])
    start = datetime.now(timezone.utc)
    held, _ = claim_place(first, offer["id"], uuid4(), start)
    end = held.expires_at
    assert end == start + HOLD

    with pytest.raises(ClaimRefusedError):
        claim_place(second, offer["id"], uuid4(), end - timedelta(seconds=1))

    # Nothing has to run for it.
    assert list_held(first, end) == {}
    assert count_taken([offer["id"]], end) == {offer["id"]: 0}
    assert cancel_claim(first, held.id, end).state_at(end) == "expired"

    claim_place(second, offer["id"], uuid4(), end)
    assert states() == ["expired", "held"]
    db.session.refresh(held)
    assert held.closed_at == held.expires_at


def test_a_place_never_outlives_the_offer(offer, people):  # noqa: F811
    user = find_user(people[0])
    end = datetime.fromisoformat(offer["ends_at"])
    db.session.execute(
        db.update(ConsumerRequest).values(created_at=end - timedelta(days=1))
    )
    db.session.commit()

    with pytest.raises(OfferNotFoundError):
        claim_place(user, offer["id"], uuid4(), end)

    held, _ = claim_place(
        user, offer["id"], uuid4(), end - timedelta(hours=1)
    )
    assert held.expires_at == end


def test_an_offer_that_was_ended_keeps_its_promise(app, owner, path, offer, people):  # noqa: F811, E501
    first, second = (sign_in(app, name) for name in people[:2])
    held = claim(first, offer)
    step(owner, path, offer, "end")

    assert claim(second, offer).status_code == 404
    assert second.get(MINE).json["offers"] == []
    [shown] = first.get(MINE).json["offers"]
    assert shown["claim"]["state"] == "held"
    assert cancel(first, held).status_code == 200
    assert first.get(MINE).json["offers"] == []


# Who may


def test_only_a_published_offer(app, owner, path, add, people):  # noqa: F811
    client = sign_in(app, people[0])
    draft = add().json["offer"]
    assert claim(client, draft).status_code == 404

    ready = step(owner, path, draft, "submit").json["offer"]
    assert claim(client, ready).status_code == 404


def test_only_who_asked_for_it(app, area, shop, offer):  # noqa: F811
    add_user("stranger")
    ask_for("helper", area.id)
    add_member(shop, "helper@demo.invalid", Role.STAFF)

    assert app.test_client().post(
        f"{MINE}/{offer['id']}/claims"
    ).status_code == 401

    for name in ("stranger", "helper", "owner"):
        assert claim(sign_in(app, name), offer).status_code == 404

    assert claim(sign_in(app, "stranger"), {"id": 999}).status_code == 404


def test_who_starts_to_work_there_can_not_claim(app, owner, path, add, shop, people):  # noqa: F811, E501
    offer = add(interest_goal=5).json["offer"]
    offer = step(owner, path, offer, "submit").json["offer"]

    for name in people[:5]:
        sign_in(app, name).put(f"{MINE}/{offer['id']}/interest")

    step(owner, path, read(owner, path), "publish")
    add_member(shop, f"{people[0]}@demo.invalid", Role.STAFF)

    assert claim(sign_in(app, people[0]), offer).status_code == 404
    assert claim(sign_in(app, people[1]), offer).status_code == 201


def test_a_closed_business(app, shop, offer, people):  # noqa: F811
    db.session.get_one(Business, shop).status = "closed"
    db.session.commit()

    assert claim(sign_in(app, people[0]), offer).status_code == 404


def test_a_claim_of_somebody_else_does_not_exist(app, offer, people):  # noqa: F811, E501
    held = claim(sign_in(app, people[0]), offer)
    other = sign_in(app, people[1])

    assert cancel(other, held).status_code == 404
    assert cancel(app.test_client(), held).status_code == 401
    assert states() == ["held"]


def test_a_request_needs_an_id(app, offer, people):  # noqa: F811
    client = sign_in(app, people[0])

    for data in (None, {}, {"request_id": 7}):
        assert client.post(
            f"{MINE}/{offer['id']}/claims", json=data
        ).status_code == 400


# What the database refuses, whatever the code does


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"state": "redeemed"},
        {"user": "real"},
        {"user": "person1", "business_id": 999},
        {"user": "person1", "state": "gone"},
    ],
)
def test_the_database_refuses(app, offer, people, values):  # noqa: F811
    claim(sign_in(app, people[0]), offer)
    add_user("real", is_synthetic=False)
    now = datetime.now(timezone.utc)
    stored = db.session.get_one(LimitedOffer, offer["id"])
    values = dict(values)
    user_id = find_user(values.pop("user", people[0]))
    db.session.add(
        OfferClaim(
            **{
                "offer_id": offer["id"],
                "business_id": stored.business_id,
                "user_id": user_id,
                "is_synthetic": True,
                "request_id": uuid4(),
                "created_at": now,
                "expires_at": now + HOLD,
                "closed_at": now if "state" in values else None,
                **values,
            }
        )
    )

    with pytest.raises(IntegrityError):
        db.session.commit()

    db.session.rollback()


def test_old_claims_are_deleted(app, offer, people):  # noqa: F811
    claim(sign_in(app, people[0]), offer)
    now = datetime.now(timezone.utc)

    delete_old_claims(now + CLAIM_RETENTION - timedelta(days=1))
    assert len(states()) == 1
    delete_old_claims(now + CLAIM_RETENTION + timedelta(days=1))
    assert states() == []


# At the same time


def test_a_hundred_people_and_ten_places(app, area, owner, path, offer):  # noqa: F811, E501
    names = [f"crowd{number}" for number in range(100)]

    for name in names:
        ask_for(name, area.id)

    answers = at_once(
        app, 100, lambda client, _: claim(client, offer), names
    )

    assert sorted(answer.status_code for answer in answers) == (
        [201] * 10 + [409] * 90
    )
    assert states() == ["held"] * 10
    assert read(owner, path)["places_taken"] == 10


def test_one_person_at_once_gets_one_place(app, offer, people):  # noqa: F811
    answers = at_once(
        app, 8, lambda client, _: claim(client, offer), people[:1] * 8
    )

    assert sorted(answer.status_code for answer in answers) == (
        [200] * 7 + [201]
    )
    assert len({answer.json["claim"]["id"] for answer in answers}) == 1
    assert states() == ["held"]


def test_places_that_run_out_are_not_given_twice(app, offer, people):  # noqa: F811, E501
    start = datetime.now(timezone.utc) - HOLD
    db.session.execute(
        db.update(LimitedOffer).values(
            capacity=2, published_at=start - timedelta(hours=1)
        )
    )
    db.session.commit()

    for name in people[:2]:
        claim_place(find_user(name), offer["id"], uuid4(), start)

    # The two who had them try again too.
    answers = at_once(
        app, 12, lambda client, _: claim(client, offer), people
    )

    assert sorted(answer.status_code for answer in answers) == (
        [201] * 2 + [409] * 10
    )
    assert states() == ["expired"] * 2 + ["held"] * 2


def test_giving_back_while_others_claim(app, owner, path, add, people):  # noqa: F811, E501
    offer = publish(owner, path, add, capacity=3)
    held = [claim(sign_in(app, name), offer) for name in people[:3]]
    answers = at_once(
        app,
        12,
        lambda client, index: (
            cancel(client, held[index]) if index < 3 else claim(client, offer)
        ),
        people,
    )
    won = [answer for answer in answers[3:] if answer.status_code == 201]

    assert {answer.status_code for answer in answers[:3]} == {200}
    assert states() == ["cancelled"] * 3 + ["held"] * len(won)
    assert len(won) <= 3


def test_nobody_claims_after_the_business_ended_it(app, owner, path, offer, people):  # noqa: F811, E501
    answers = at_once(
        app,
        6,
        lambda client, index: (
            step(client, path, offer, "end")
            if index == 0
            else claim(client, offer)
        ),
        ["owner", *people[:5]],
    )
    ended = db.session.get_one(LimitedOffer, offer["id"])
    db.session.refresh(ended)

    assert answers[0].status_code == 200
    assert {answer.status_code for answer in answers[1:]} <= {201, 404}
    assert all(
        held.created_at <= ended.ends_at + timedelta(seconds=1)
        for held in db.session.scalars(db.select(OfferClaim))
    )
    assert claim(sign_in(app, people[6]), offer).status_code == 404
