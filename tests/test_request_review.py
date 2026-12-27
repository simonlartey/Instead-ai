"""How an admin checks a request for a business, and what follows."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.businesses.request_review import CODE_LIFETIME, MAX_TRIES
from app.extensions import db
from app.models import (
    Business,
    BusinessChange,
    BusinessMember,
    BusinessRequest,
    User,
)
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_requests import (  # noqa: F401
    MINE,
    ada,
    ben,
    claim,
    number_of,
    read,
    register,
    town,
)


REVIEW = "/api/v1/admin/business-requests"
POINT = {"latitude": 44.5, "longitude": -69.6}


@pytest.fixture()
def admin(app, town):
    return sign_in(app, "admin")


def decide(client, number, step, **values):
    return client.post(
        f"{REVIEW}/{number}/{step}",
        json={"version": read(number).version, **values},
    )


def get_code(admin, number):
    response = decide(admin, number, "code", method="phone")
    assert response.status_code == 200, response.json

    return response.json["code"]


def confirm(client, admin, number):
    response = client.post(
        f"{MINE}/{number}/code", json={"code": get_code(admin, number)}
    )
    assert response.status_code == 200, response.json


def roles(business_id):
    db.session.expire_all()

    return {
        db.session.get(User, member.user_id).display_name: member.role
        for member in db.session.scalars(
            db.select(BusinessMember).filter_by(business_id=business_id)
        )
    }


# From the request to the team


def test_a_claim_from_start_to_team(ada, admin, town):
    number = number_of(claim(ada, town["free"], message="I run it"))
    path = f"{ROUTES}{town['free']}/members"
    assert ada.get(MINE).json["requests"][0]["state"] == "waiting"
    # Asking gives no rights, and neither does the right code.
    assert ada.get(path).json == NOT_FOUND
    confirm(ada, admin, number)
    assert ada.get(MINE).json["requests"][0]["state"] == "confirmed"
    assert ada.get(path).json == NOT_FOUND
    assert roles(town["free"]) == {}

    [waiting] = admin.get(REVIEW).json["requests"]
    assert waiting["email"] == "ada@demo.invalid"
    assert waiting["message"] == "I run it"
    assert waiting["area"] == "Town"
    assert waiting["has_owner"] is False

    response = decide(admin, number, "approve")
    assert response.json == {
        "state": "approved",
        "business_id": town["free"],
    }
    assert roles(town["free"]) == {"ada": "owner"}
    assert admin.get(REVIEW).json["requests"] == []
    [own] = ada.get(MINE).json["requests"]
    assert own["state"] == "approved"
    assert own["business_id"] == town["free"]

    # The owner runs the team of this business, and of no other.
    added = ada.post(
        path, json={"email": "ben@demo.invalid", "role": "staff"}
    )
    assert added.status_code == 201, added.json
    assert roles(town["free"]) == {"ada": "owner", "ben": "staff"}
    assert ada.get(f"{ROUTES}{town['owned']}/members").json == NOT_FOUND


def test_a_new_business_from_start_to_team(ada, admin, town):
    number = number_of(register(ada, town["area"]))
    count = db.session.scalar(db.select(db.func.count(Business.id)))
    confirm(ada, admin, number)

    assert decide(admin, number, "approve").status_code == 409
    far = decide(admin, number, "approve", latitude=10, longitude=10)
    assert far.status_code == 400
    # Neither of them left half a business.
    assert (
        db.session.scalar(db.select(db.func.count(Business.id))) == count
    )

    response = decide(admin, number, "approve", **POINT)
    assert response.status_code == 200, response.json
    business = db.session.get(Business, response.json["business_id"])
    assert (business.name, business.community_id, business.is_synthetic) == (
        "New Diner",
        town["area"],
        True,
    )
    assert roles(business.id) == {"ada": "owner"}
    assert ada.get(f"{ROUTES}{business.id}/members").status_code == 200


def test_the_history_names_the_admin(ada, admin, town):
    add_member(town["free"], "ada@demo.invalid", Role.STAFF)
    number = number_of(claim(ada, town["free"]))
    confirm(ada, admin, number)
    decide(admin, number, "approve")

    change = db.session.scalars(
        db.select(BusinessChange).order_by(BusinessChange.id.desc())
    ).first()
    assert change.action == "member_changed"
    assert db.session.get(User, change.user_id).display_name == "admin"
    assert (change.before, change.after) == (
        {"role": "staff"},
        {"role": "owner"},
    )


# What nobody gets around


@pytest.mark.parametrize("state", ["waiting", "checking"])
def test_no_approval_without_the_code(ada, admin, town, state):
    number = number_of(claim(ada, town["free"]))

    if state == "checking":
        get_code(admin, number)

    assert decide(admin, number, "approve").status_code == 409
    assert roles(town["free"]) == {}


def test_only_an_admin_reviews(app, ada, ben, town):
    number = number_of(claim(ada, town["free"]))
    guest = app.test_client()

    for client, status in ((guest, 401), (ada, 403), (ben, 403)):
        assert client.get(REVIEW).status_code == status

        for step in ("code", "approve", "reject"):
            assert decide(client, number, step).status_code == status

    assert guest.get(MINE).status_code == 401
    assert guest.post(MINE, json={}).status_code == 401
    assert read(number).state == "waiting"


def test_an_admin_does_not_review_their_own(app, admin, town):
    number = number_of(claim(admin, town["free"]))

    for step in ("code", "approve", "reject"):
        response = decide(admin, number, step, method="phone", reason="No")
        assert response.status_code == 409

    # The database says so too.
    with pytest.raises(IntegrityError, match="ck_business_requests_reviewer"):
        db.session.execute(
            db.update(BusinessRequest).values(
                reviewer_id=BusinessRequest.user_id
            )
        )

    db.session.rollback()
    confirm(admin, sign_in(app, "second"), number)


def test_the_person_never_sees_the_code(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    code = get_code(admin, number)
    answer = ada.get(MINE)

    assert re.fullmatch(r"[2-9A-Z]{4}-[2-9A-Z]{4}", code)
    assert code not in answer.text
    assert answer.json["requests"][0].keys() == {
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
    # Not saved either, so the admin can't look it up later.
    assert code not in admin.get(REVIEW).text
    assert code.replace("-", "").encode() not in read(number).code_hash


def test_requests_of_others_look_like_none(ada, ben, admin, town):
    number = number_of(claim(ada, town["free"]))
    code = get_code(admin, number)

    for path in (f"{number}", "999", f"{2**31}", f"{2**80}"):
        assert (
            ben.post(f"{MINE}/{path}/code", json={"code": code}).json
            == ben.post(f"{MINE}/{path}/withdraw").json
            == NOT_FOUND
        )

    assert ben.get(MINE).json["requests"] == []
    assert read(number).state == "checking"
    assert read(number).tries_left == MAX_TRIES


def test_a_code_fits_one_request(ada, ben, admin, town):
    first = number_of(claim(ada, town["free"]))
    second = number_of(claim(ben, town["free"]))
    code = get_code(admin, first)
    get_code(admin, second)

    response = ben.post(f"{MINE}/{second}/code", json={"code": code})
    assert response.status_code == 400
    assert response.json["error"]["code"] == "wrong_code"


def test_a_code_ends_after_wrong_tries(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    code = get_code(admin, number)

    for left in range(MAX_TRIES - 1, -1, -1):
        response = ada.post(f"{MINE}/{number}/code", json={"code": "2222"})
        assert response.status_code == 400
        assert read(number).tries_left == left

    right = ada.post(f"{MINE}/{number}/code", json={"code": code})
    assert right.status_code == 409
    assert ada.get(MINE).json["requests"][0]["can_enter_code"] is False

    # A new code starts again. Small letters and spaces are fine.
    new = get_code(admin, number).lower().replace("-", " ")
    assert ada.post(f"{MINE}/{number}/code", json={"code": code}).is_json
    assert read(number).state == "checking"
    for _ in range(2):  # The first answer may get lost.
        response = ada.post(f"{MINE}/{number}/code", json={"code": new})
        assert response.json["request"]["state"] == "confirmed"


def test_a_code_ends_after_a_week(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    code = get_code(admin, number)
    item = read(number)
    left = item.code_expires_at - datetime.now(timezone.utc)
    assert CODE_LIFETIME - timedelta(minutes=1) < left <= CODE_LIFETIME
    item.code_expires_at = datetime.now(timezone.utc)
    db.session.commit()

    response = ada.post(f"{MINE}/{number}/code", json={"code": code})
    assert response.status_code == 409
    assert read(number).state == "checking"


@pytest.mark.parametrize("moment", ["code", "approve"])
def test_an_owner_who_came_first_stays(ada, admin, town, moment):
    number = number_of(claim(ada, town["free"]))

    if moment == "approve":
        confirm(ada, admin, number)

    add_member(town["free"], "owner@demo.invalid", Role.OWNER)

    assert (
        decide(admin, number, moment, method="phone").status_code == 409
    )
    assert admin.get(REVIEW).json["requests"][0]["has_owner"] is True
    assert roles(town["free"]) == {"owner": "owner"}


def test_a_business_that_closed(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    confirm(ada, admin, number)
    db.session.get(Business, town["free"]).status = "closed"
    db.session.commit()

    assert decide(admin, number, "approve").status_code == 409
    response = decide(admin, number, "reject", reason="It closed.")
    assert response.json == {"state": "rejected"}


# At the same moment


def test_two_approvals_at_once_give_one_owner(app, ada, ben, admin, town):
    numbers = [number_of(claim(client, town["free"])) for client in (ada, ben)]

    for client, number in zip((ada, ben), numbers, strict=True):
        confirm(client, admin, number)

    versions = [read(number).version for number in numbers]
    db.session.rollback()
    responses = at_once(
        app,
        2,
        lambda client, index: client.post(
            f"{REVIEW}/{numbers[index]}/approve",
            json={"version": versions[index]},
        ),
        ["admin", "second"],
    )

    assert sorted(item.status_code for item in responses) == [200, 409]
    assert list(roles(town["free"]).values()) == ["owner"]


def test_two_new_ones_with_one_name_at_once(app, ada, ben, admin, town):
    numbers = [
        number_of(register(client, town["area"], name))
        for client, name in ((ada, "New Diner"), (ben, "new diner"))
    ]

    for client, number in zip((ada, ben), numbers, strict=True):
        confirm(client, admin, number)

    versions = [read(number).version for number in numbers]
    db.session.rollback()
    responses = at_once(
        app,
        2,
        lambda client, index: client.post(
            f"{REVIEW}/{numbers[index]}/approve",
            json={"version": versions[index], **POINT},
        ),
        ["admin", "second"],
    )

    assert sorted(item.status_code for item in responses) == [200, 409]


def test_guesses_at_once_are_all_counted(app, ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    get_code(admin, number)
    db.session.rollback()
    responses = at_once(
        app,
        8,
        lambda client, _: client.post(
            f"{MINE}/{number}/code", json={"code": "2222"}
        ),
        ["ada"] * 8,
    )

    statuses = sorted(item.status_code for item in responses)
    assert statuses == [400] * MAX_TRIES + [409] * (8 - MAX_TRIES)


# Decisions


def test_a_rejection_says_why(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    assert decide(admin, number, "reject").status_code == 400
    decide(admin, number, "reject", reason="Nobody there knows you.")

    [item] = ada.get(MINE).json["requests"]
    assert item["state"] == "rejected"
    assert item["reason"] == "Nobody there knows you."
    # It is over, but the person can ask again.
    assert decide(admin, number, "reject", reason="No").status_code == 409
    assert ada.post(f"{MINE}/{number}/withdraw").status_code == 409
    assert claim(ada, town["free"]).status_code == 201


def test_withdrawing_ends_the_code(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    code = get_code(admin, number)

    for _ in range(2):
        response = ada.post(f"{MINE}/{number}/withdraw")
        assert response.json["request"]["state"] == "withdrawn"

    assert read(number).code_hash is None
    late = ada.post(f"{MINE}/{number}/code", json={"code": code})
    assert late.status_code == 409


def test_an_old_page_decides_nothing(ada, admin, town):
    number = number_of(claim(ada, town["free"]))
    old = read(number).version
    confirm(ada, admin, number)

    response = admin.post(f"{REVIEW}/{number}/approve", json={"version": old})
    assert response.status_code == 409
    assert roles(town["free"]) == {}
    assert decide(admin, number, "code", method="phone").status_code == 409


def test_wrong_decisions_are_refused(ada, admin, town):
    number = number_of(register(ada, town["area"]))

    for method in (None, "email", ["phone"]):
        response = decide(admin, number, "code", method=method)
        assert response.status_code == 400

    assert admin.post(f"{REVIEW}/{number}/code", json=[]).status_code == 400
    assert admin.post(f"{REVIEW}/{2**40}/code", json={}).status_code == 400
    confirm(ada, admin, number)

    for latitude in (None, True, "44", float("nan"), 95):
        response = decide(
            admin, number, "approve", latitude=latitude, longitude=-69.6
        )
        assert response.status_code == 400, latitude
