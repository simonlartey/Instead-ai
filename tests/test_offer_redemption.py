"""The code of a place, and taking it at the counter once."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.businesses.members import add_member, remove_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import Business, OfferClaim, OfferRedemption, User
from app.offers.claims import HOLD, ClaimRefusedError
from app.offers.redemption import ALPHABET, open_code, redeem
from tests.test_business_access import sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_user
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_claims import (  # noqa: F401
    cancel,
    claim,
    find_user,
    offer,
    states,
)
from tests.test_offer_interest import MINE, people, read  # noqa: F401
from tests.test_offer_steps import step
from tests.test_opportunity_api import load, shop  # noqa: F401


@pytest.fixture()
def staff(app, shop):  # noqa: F811
    for name in ("staff", "staff2"):
        add_user(name)
        add_member(shop, f"{name}@demo.invalid", Role.STAFF)

    return sign_in(app, "staff")


@pytest.fixture()
def guest(app, people):  # noqa: F811
    return sign_in(app, people[0])


@pytest.fixture()
def held(guest, offer):  # noqa: F811
    return claim(guest, offer)


def show(client, answer):
    claim_id = answer.json["claim"]["id"]

    return client.post(f"/api/v1/me/claims/{claim_id}/code")


@pytest.fixture()
def code(guest, held):
    return show(guest, held).json["code"]


def use(client, shop, code, request_id=None):  # noqa: F811
    return client.post(
        f"/api/v1/businesses/{shop}/redemptions",
        json={"code": code, "request_id": str(request_id or uuid4())},
    )


def test_staff_take_a_code_once(owner, path, guest, staff, shop, code):  # noqa: F811, E501
    # Typed by hand, with small letters and without the line.
    answer = use(staff, shop, f" {code.lower().replace('-', ' ')} ")

    assert answer.status_code == 200
    # What the person gets, and nothing about who they are.
    assert set(answer.json) == {"offer"}
    assert set(answer.json["offer"]) == {"title", "details", "price_cents"}

    again = use(staff, shop, code)
    assert again.status_code == 409
    assert "already used" in again.json["error"]["message"]

    [redemption] = db.session.scalars(db.select(OfferRedemption))
    assert redemption.user_id == find_user("staff")
    assert states() == ["redeemed"]
    assert read(owner, path)["places_taken"] == 1
    assert guest.get(MINE).json["offers"][0]["claim"]["state"] == "redeemed"


def test_a_used_place_is_final(guest, staff, shop, offer, held, code):  # noqa: F811, E501
    use(staff, shop, code)

    assert cancel(guest, held).status_code == 409
    assert show(guest, held).status_code == 409
    # The offer is for once.
    assert claim(guest, offer).json["claim"]["state"] == "redeemed"
    assert states() == ["redeemed"]


def test_a_lost_answer_can_be_asked_again(staff, shop, code):  # noqa: F811
    request_id = uuid4()
    first = use(staff, shop, code, request_id)

    assert use(staff, shop, code, request_id).json == first.json
    assert use(staff, shop, code, request_id).status_code == 200


def test_one_request_is_for_one_code(app, people, offer, staff, shop, code):  # noqa: F811, E501
    other = sign_in(app, people[1])
    second = show(other, claim(other, offer)).json["code"]
    request_id = uuid4()
    use(staff, shop, code, request_id)

    assert use(staff, shop, second, request_id).status_code == 409
    assert states() == ["held", "redeemed"]


# The code


def test_only_the_hash_of_a_code_is_saved(guest, held):
    codes = {show(guest, held).json["code"] for _ in range(5)}
    saved = db.session.scalar(db.select(OfferClaim))

    assert len(codes) == 5
    assert len(saved.code_hash) == 32

    for code in codes:
        assert len(code) == 9 and set(code) <= {*ALPHABET, "-"}
        assert code.replace("-", "").encode() not in saved.code_hash


def test_a_new_code_replaces_the_old_one(guest, staff, shop, held, code):  # noqa: F811, E501
    new = show(guest, held).json["code"]

    assert use(staff, shop, code).status_code == 404
    assert use(staff, shop, new).status_code == 200


def test_only_the_person_opens_their_code(app, people, held):  # noqa: F811
    assert show(sign_in(app, people[1]), held).status_code == 404
    assert show(app.test_client(), held).status_code == 401


def test_a_place_that_was_given_back(guest, staff, shop, held, code):  # noqa: F811, E501
    cancel(guest, held)

    assert use(staff, shop, code).status_code == 409
    assert show(guest, held).status_code == 409


def test_a_code_works_until_the_last_moment(app, people, shop, offer, held, code):  # noqa: F811, E501
    business = db.session.get_one(Business, shop)
    guest_id = find_user(people[0])
    saved = db.session.scalar(db.select(OfferClaim))
    end = saved.expires_at
    assert end - saved.created_at == HOLD

    with pytest.raises(ClaimRefusedError, match="ran out"):
        redeem(business, find_user("owner"), code, uuid4(), end)

    with pytest.raises(ClaimRefusedError):
        open_code(guest_id, saved.id, end)

    just_before = end - timedelta(seconds=1)
    redeem(business, find_user("owner"), code, uuid4(), just_before)
    assert states() == ["redeemed"]


def test_a_code_still_works_after_the_offer_was_ended(owner, path, staff, shop, offer, code):  # noqa: F811, E501
    step(owner, path, offer, "end")

    assert use(staff, shop, code).status_code == 200


# Who may


def test_the_code_of_another_business_looks_wrong(app, shop, code, staff):  # noqa: F811, E501
    first = db.session.get_one(Business, shop)
    other = Business(
        community_id=first.community_id,
        name="Invented Rival",
        is_synthetic=True,
    )
    db.session.add(other)
    db.session.commit()
    add_user("rival")
    add_member(other.id, "rival@demo.invalid", Role.OWNER)
    rival = sign_in(app, "rival")

    stolen = use(rival, other.id, code)
    invented = use(rival, other.id, "2222-2222")
    assert stolen.status_code == invented.status_code == 404
    assert stolen.json == invented.json
    # And not at the first business either.
    assert use(rival, shop, code).status_code == 404
    assert states() == ["held"]


def test_nobody_else_takes_codes(app, people, guest, shop, staff, code):  # noqa: F811, E501
    assert use(app.test_client(), shop, code).status_code == 401
    assert use(guest, shop, code).status_code == 404

    remove_member(shop, "staff@demo.invalid")
    assert use(staff, shop, code).status_code == 404
    assert states() == ["held"]


def test_nobody_takes_their_own_code(guest, people, staff, shop, code):  # noqa: F811, E501
    add_member(shop, f"{people[0]}@demo.invalid", Role.STAFF)

    assert use(guest, shop, code).status_code == 409
    assert use(staff, shop, code).status_code == 200


@pytest.mark.parametrize("code", ["", None, 7, "2" * 21, "\x00"])
def test_what_is_no_code(staff, shop, code):  # noqa: F811
    assert use(staff, shop, code).status_code == 400


def test_the_record_stays_when_somebody_leaves(staff, shop, code):  # noqa: F811, E501
    use(staff, shop, code)
    db.session.execute(db.delete(User).where(User.id == find_user("staff")))
    db.session.commit()

    [redemption] = db.session.scalars(db.select(OfferRedemption))
    assert redemption.user_id is None


# At the same time


def test_two_of_the_staff_with_one_code(app, shop, staff, code):  # noqa: F811
    answers = at_once(
        app,
        8,
        lambda client, _: use(client, shop, code),
        ["staff", "staff2"] * 4,
    )

    assert sorted(answer.status_code for answer in answers) == (
        [200] + [409] * 7
    )
    assert db.session.scalar(
        db.select(db.func.count(OfferRedemption.claim_id))
    ) == 1


def test_giving_back_while_the_code_is_taken(app, people, shop, staff, held, code):  # noqa: F811, E501
    answers = at_once(
        app,
        2,
        lambda client, index: (
            cancel(client, held) if index else use(client, shop, code)
        ),
        ["staff", people[0]],
    )

    # Exactly one of the two happens.
    assert sorted(answer.status_code for answer in answers) == [200, 409]
    won = "redeemed" if answers[0].status_code == 200 else "cancelled"
    assert states() == [won]


def test_a_new_code_while_the_old_one_is_taken(app, people, shop, staff, held, code):  # noqa: F811, E501
    answers = at_once(
        app,
        2,
        lambda client, index: (
            show(client, held) if index else use(client, shop, code)
        ),
        ["staff", people[0]],
    )

    assert [answer.status_code for answer in answers] in (
        [200, 409], [404, 200]
    )
    assert states() == (
        ["redeemed"] if answers[0].status_code == 200 else ["held"]
    )
