"""How a business takes an offer from a draft to its end."""

from datetime import datetime, timedelta, timezone

import pytest

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import Business, BusinessChange, LimitedOffer, User
from app.offers import service
from app.offers.models import OfferState
from app.offers.service import take_step
from app.offers.steps import Action, is_allowed, list_actions
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_business, add_user
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import (  # noqa: F401
    add,
    body,
    owner,
    path,
    real,
)
from tests.test_opportunity_api import load, shop  # noqa: F401


def step(client, path, offer, action, version=None):
    return client.post(
        f"{path}/{offer['id']}/actions",
        json={"action": action, "version": version or offer["version"]},
    )


def read_steps():
    db.session.rollback()

    return [
        (item.before["state"], item.after["state"])
        for item in db.session.scalars(
            db.select(BusinessChange)
            .filter_by(action="limited_offer_step")
            .order_by(BusinessChange.id)
        )
    ]


def test_an_offer_from_start_to_end(owner, path, add, body):
    offer = add().json["offer"]
    assert offer["actions"] == ["submit", "cancel"]

    changed = {**body, "title": "Late menu", "version": 1}
    offer = owner.put(f"{path}/{offer['id']}", json=changed).json["offer"]
    assert (offer["title"], offer["version"]) == ("Late menu", 2)

    # Nobody has to be asked, and an invented offer needs no review.
    offer = step(owner, path, offer, "submit").json["offer"]
    assert offer["state"] == "ready"
    offer = step(owner, path, offer, "publish").json["offer"]
    assert offer["state"] == "published"
    assert offer["actions"] == ["end"]
    offer = step(owner, path, offer, "end").json["offer"]
    assert (offer["state"], offer["actions"]) == ("ended", [])

    nobody = {"told_at_least": None, "claimed": 0, "came": 0}
    assert owner.get(path).json["offers"] == [{**offer, "people": nobody}]
    assert read_steps() == [
        ("draft", "ready"), ("ready", "published"), ("published", "ended")
    ]


def test_it_runs_until_midnight_in_the_area(owner, path, add, shop):  # noqa: F811
    offer = step(owner, path, add(runs_days=1).json["offer"], "submit").json[
        "offer"
    ]
    business = db.session.get(Business, shop)
    user_id = db.session.scalar(db.select(User.id))
    # 11 PM on December 22 in New York.
    now = datetime(2026, 12, 23, 4, tzinfo=timezone.utc)
    saved = take_step(
        business, user_id, offer["id"], 2, Action.PUBLISH, now=now
    )

    end = datetime(2026, 12, 23, 5, tzinfo=timezone.utc)
    assert saved.ends_at == end
    assert saved.state_at(end - timedelta(seconds=1)) == "published"
    assert saved.state_at(end) == "ended"

    # It is over, also if no job has written that down.
    with pytest.raises(service.OfferConflictError, match="ended"):
        take_step(business, user_id, offer["id"], 3, Action.END, now=end)


def test_asking_people_first(owner, path, add, shop):  # noqa: F811
    offer = add(interest_goal=5).json["offer"]
    offer = step(owner, path, offer, "submit").json["offer"]
    assert offer["state"] == "collecting"

    # The goal is not reached, so it can't be published.
    response = step(owner, path, offer, "publish")
    assert response.status_code == 409
    assert "collecting" in response.json["error"]["message"]

    saved = db.session.get(LimitedOffer, offer["id"])
    assert saved.state_at(saved.collects_until) == "cancelled"


STEPS = {
    ("draft", "submit"),
    ("draft", "cancel"),
    ("in_review", "take_back"),
    ("in_review", "approve"),
    ("in_review", "send_back"),
    ("in_review", "cancel"),
    ("collecting", "cancel"),
    ("ready", "publish"),
    ("ready", "cancel"),
    ("published", "end"),
}


@pytest.mark.parametrize("state", OfferState)
@pytest.mark.parametrize("action", Action)
def test_every_step_from_every_state(state, action):
    assert is_allowed(state, action) is ((state, action) in STEPS)


def test_the_business_is_never_offered_the_review():
    actions = list_actions(OfferState.IN_REVIEW)
    assert actions == ["take_back", "cancel"]


@pytest.mark.parametrize("action", ["approve", "send_back", "x", 1, [], None])
def test_other_actions_are_refused(owner, path, add, action):
    response = step(owner, path, add().json["offer"], action)

    assert response.status_code == 400


def test_a_repeated_step_is_done_once(owner, path, add):
    offer = add().json["offer"]
    first = step(owner, path, offer, "submit")
    second = step(owner, path, offer, "submit")

    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json == second.json
    assert len(read_steps()) == 1

    # Another action from the old version is a conflict.
    assert step(owner, path, offer, "cancel").status_code == 409


def test_only_a_draft_can_change(owner, path, add, body):
    offer = step(owner, path, add().json["offer"], "submit").json["offer"]
    response = owner.put(
        f"{path}/{offer['id']}", json={**body, "version": offer["version"]}
    )

    assert response.status_code == 409
    assert "Only a draft" in response.json["error"]["message"]


def test_steps_of_another_business(app, area, path, add):  # noqa: F811
    offer = add().json["offer"]
    other = add_business(area.id, "Rival")
    add_user("rival")
    add_member(other, "rival@demo.invalid", Role.OWNER)
    rival = sign_in(app, "rival")

    # Neither through the other business nor through the own one.
    for place in (path, f"{ROUTES}{other}/offers"):
        assert step(rival, place, offer, "cancel").json == NOT_FOUND

    assert read_steps() == []


def test_a_cancelled_offer_makes_room(owner, path, add, monkeypatch):
    monkeypatch.setattr(service, "MAX_OPEN_OFFERS", 1)
    offer = add().json["offer"]
    assert add().status_code == 409

    step(owner, path, offer, "cancel")
    assert add().status_code == 201


# Review of real offers


REVIEW = "/api/v1/admin/offers"


def test_an_admin_reads_a_real_offer_first(app, real):
    path, draft = real
    host, admin = sign_in(app, "host"), sign_in(app, "admin")
    offer = step(host, path, draft, "submit").json["offer"]
    assert offer["state"] == "in_review"

    [waiting] = admin.get(REVIEW).json["offers"]
    assert waiting["business"] == "Real Diner"

    offer = admin.post(
        f"{REVIEW}/{offer['id']}/send-back",
        json={"version": 2, "note": "Say what is in the bowl."},
    ).json["offer"]
    assert (offer["state"], offer["review_note"]) == (
        "draft", "Say what is in the bowl."
    )

    offer = step(host, path, offer, "submit").json["offer"]
    response = admin.post(
        f"{REVIEW}/{offer['id']}/approve", json={"version": 4}
    )
    assert response.json["offer"]["state"] == "collecting"
    assert response.json["offer"]["review_note"] is None
    assert admin.get(REVIEW).json["offers"] == []


def test_only_an_admin_reviews(app, real):
    path, draft = real
    host = sign_in(app, "host")
    step(host, path, draft, "submit")
    one = f"{REVIEW}/{draft['id']}"

    for client, status in ((host, 403), (app.test_client(), 401)):
        assert client.get(REVIEW).status_code == status

        for name in ("approve", "send-back"):
            response = client.post(
                f"{one}/{name}", json={"version": 2, "note": "x"}
            )
            assert response.status_code == status

    admin = sign_in(app, "admin")
    assert admin.post(f"{REVIEW}/999/approve", json={"version": 1}
                      ).status_code == 404
    assert admin.post(f"{one}/approve").status_code == 400
    assert admin.post(f"{one}/send-back", json={"version": 2}
                      ).status_code == 400


def test_the_page_for_the_review(app, real):
    path, draft = real
    host, admin = sign_in(app, "host"), sign_in(app, "admin")
    assert "Nothing waits for you." in admin.get("/admin/offers").text

    db.session.get_one(LimitedOffer, draft["id"]).title = (
        "<script>alert(1)</script>"
    )
    db.session.commit()
    offer = step(host, path, draft, "submit").json["offer"]
    page = admin.get("/admin/offers").text

    assert "Real Diner" in page
    assert "$10.00" in page
    assert f'data-version="{offer["version"]}"' in page
    assert "<script>alert" not in page


def test_only_an_admin_sees_the_page(app, real):
    host = sign_in(app, "host")

    assert host.get("/admin/offers").status_code == 404
    assert app.test_client().get("/admin/offers").status_code == 302
    assert "/admin/offers" not in host.get("/dashboard").text
    assert "/admin/offers" in sign_in(app, "admin").get("/dashboard").text


def test_an_offer_that_was_taken_back_is_not_approved(app, real):
    path, draft = real
    host, admin = sign_in(app, "host"), sign_in(app, "admin")
    offer = step(host, path, draft, "submit").json["offer"]
    step(host, path, offer, "take_back")

    # Both would lead to a draft, but the note of the admin was not saved.
    for name in ("approve", "send-back"):
        response = admin.post(
            f"{REVIEW}/{offer['id']}/{name}", json={"version": 2, "note": "x"}
        )
        assert response.status_code == 409


# At the same time


def test_clicks_at_the_same_time_publish_once(app, owner, path, add):
    offer = step(owner, path, add().json["offer"], "submit").json["offer"]
    responses = at_once(
        app, 8, lambda client, _: step(client, path, offer, "publish")
    )

    assert {item.status_code for item in responses} == {200}
    assert len({item.json["offer"]["ends_at"] for item in responses}) == 1
    assert read_steps() == [("draft", "ready"), ("ready", "published")]


def test_publish_and_cancel_at_the_same_time(app, owner, path, add):
    offer = step(owner, path, add().json["offer"], "submit").json["offer"]
    responses = at_once(
        app,
        8,
        lambda client, index: step(
            client, path, offer, ["publish", "cancel"][index % 2]
        ),
    )

    assert sorted(item.status_code for item in responses) == (
        [200] * 4 + [409] * 4
    )
    assert len(read_steps()) == 2
