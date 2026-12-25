"""What came of an offer, against stories where the answer is known."""

import json
from datetime import timedelta
from uuid import uuid4

import pytest

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.gaps.decisions import make_decisions
from app.models import Business, LimitedOffer
from app.offers.agreement import set_messages
from app.offers.messages import deliver_next
from app.offers.results import is_too_early, read_results
from tests.test_business_access import NOT_FOUND, sign_in
from tests.test_business_members import add_user
from tests.test_gap_decisions import NOW, answer, area, request  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_claims import cancel, claim, find_user, publish
from tests.test_offer_interest import people  # noqa: F401
from tests.test_offer_redemption import show, use
from tests.test_opportunity_api import load, shop  # noqa: F401
from tests.test_portal import EXAMPLES, describe, differ


@pytest.fixture()
def offer(owner, path, add):  # noqa: F811
    """An offer that was published in the morning of December 23."""

    offer = publish(owner, path, add)
    db.session.execute(
        db.update(LimitedOffer).values(
            published_at=NOW, ends_at=NOW + timedelta(days=14)
        )
    )
    db.session.commit()

    return offer


@pytest.fixture()
def results(owner, path, offer):  # noqa: F811
    return lambda: owner.get(f"{path}/{offer['id']}/results").json


# The people


def test_told_claimed_and_came(app, owner, path, add, shop, people):  # noqa: F811, E501
    for name in people[:8]:
        set_messages(find_user(name), True)

    offer = publish(owner, path, add)

    while deliver_next() is not None:
        pass

    clients = [sign_in(app, name) for name in people]
    held = [claim(client, offer) for client in clients[:7]]

    for client, place in zip(clients[:4], held[:4], strict=True):
        use(owner, shop, show(client, place).json["code"])

    # Claimed twice, but it is one person.
    cancel(clients[6], held[6])
    claim(clients[6], offer)

    found = owner.get(f"{path}/{offer['id']}/results").json
    # 8 were told, rounded down to a multiple of 5.
    assert found["told_at_least"] == 5
    assert (found["claimed"], found["came"]) == (7, 4)

    for name in people[:4]:
        set_messages(find_user(name), False)

    # Too few to show, and who left is not counted.
    found = owner.get(f"{path}/{offer['id']}/results").json
    assert found["told_at_least"] is None


# The need before and after. Each story has a known answer.


@pytest.mark.parametrize(
    "asked, missed, met, key",
    [
        # Fewer people miss it.
        (12, 3, 9, (10, None, 5)),
        # Nothing changed.
        (12, 11, 0, (10, 10, None)),
        # It got worse, and that is shown just the same.
        (26, 24, 2, (25, 20, None)),
        # Almost nobody asks any more.
        (4, 4, 0, (None, None, None)),
    ],
)
def test_the_need_before_and_after(area, results, offer, asked, missed, met, key):  # noqa: F811, E501
    # Before: the 12 people of the opportunity, and 11 who found nothing.
    answer(area, range(11), "not_found")
    make_decisions(NOW)
    # After: on a Friday evening in January.
    later = {"at": NOW + timedelta(days=16, hours=10)}
    request(area, range(100, 100 + asked), **later)
    answer(area, range(100, 100 + missed), "not_found", **later)
    answer(area, range(200, 200 + met), "found", **later)
    # Somebody else keeps the area alive.
    request(area, range(300, 306), category="coffee", **later)
    make_decisions(NOW + timedelta(days=29))

    need = results()["need"]
    assert need["before"] == {
        "last_day": "2026-12-22",
        "asked_at_least": 10,
        "found_at_least": None,
        "not_found_at_least": 10,
    }
    assert need["after"] == {
        "last_day": "2027-01-20",
        "asked_at_least": key[0],
        "not_found_at_least": key[1],
        "found_at_least": key[2],
    }


def test_four_whole_weeks_have_to_pass(area, results, shop, offer):  # noqa: F811, E501
    # These weeks still have some days from before the offer.
    request(area, range(12), at=NOW + timedelta(days=9, hours=10))
    make_decisions(NOW + timedelta(days=28))
    need = results()["need"]
    assert need["after"] is None
    assert need["after_ready_on"] == "2027-01-21"

    found = read_results(db.session.get_one(Business, shop), offer["id"])
    assert is_too_early(found, NOW + timedelta(days=28))
    assert not is_too_early(found, NOW + timedelta(days=29))


def test_a_day_without_a_decision(area, results, offer):  # noqa: F811
    request(area, range(12), at=NOW + timedelta(days=16, hours=10))
    make_decisions(NOW + timedelta(days=32))
    assert results()["need"]["after"]["last_day"] == "2027-01-23"

    # Much later is about something else.
    db.session.execute(db.text("UPDATE gap_decisions SET day = day + 9"))
    db.session.commit()
    assert results()["need"]["after"] is None


# Who may see it


def test_a_draft_has_no_results(owner, path, add):  # noqa: F811
    draft = add().json["offer"]

    assert owner.get(f"{path}/{draft['id']}/results").status_code == 409


def test_no_other_business_sees_it(app, area, shop, path, offer):  # noqa: F811, E501
    other = Business(
        community_id=area.id, name="Invented Rival", is_synthetic=True
    )
    db.session.add(other)
    db.session.commit()
    add_user("rival")
    add_member(other.id, "rival@demo.invalid", Role.OWNER)
    add_user("helper")
    add_member(shop, "helper@demo.invalid", Role.STAFF)
    rival = sign_in(app, "rival")
    results = f"{offer['id']}/results"

    # At its own address, and as if the offer were of the rival.
    assert rival.get(f"{path}/{results}").json == NOT_FOUND
    assert rival.get(
        f"/api/v1/businesses/{other.id}/offers/{results}"
    ).json == NOT_FOUND
    assert sign_in(app, "helper").get(f"{path}/{results}").json == NOT_FOUND
    assert app.test_client().get(f"{path}/{results}").status_code == 401


def test_nothing_says_who(app, owner, path, shop, offer, people, results):  # noqa: F811, E501
    guest = sign_in(app, people[0])
    use(owner, shop, show(guest, claim(guest, offer)).json["code"], uuid4())
    text = json.dumps(results())

    assert people[0] not in text
    assert "user" not in text


def test_the_example_of_the_portal_is_like_a_real_answer(results):
    example = json.loads((EXAMPLES / "results.json").read_text())

    assert differ(describe(example), describe(results())) == []
