"""How owners manage the people of their business."""

import pytest

from app.businesses import team
from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import Business, BusinessChange, BusinessMember, User
from tests.test_business_access import NOT_FOUND, ROUTES, sign_in
from tests.test_business_catalog import at_once
from tests.test_business_members import add_user, places  # noqa: F401


@pytest.fixture()
def path(places):  # noqa: F811
    return f"{ROUTES}{places['one']}/members"


@pytest.fixture()
def owner(app, places):  # noqa: F811
    return sign_in(app, "owner")


@pytest.fixture()
def ids(places):  # noqa: F811
    return {
        user.display_name: user.id
        for user in db.session.scalars(db.select(User))
    }


def add(client, path, name, role="staff"):
    return client.post(
        path, json={"email": f"{name}@demo.invalid", "role": role}
    )


def read_roles(business_id):
    db.session.rollback()

    rows = db.session.execute(
        db.select(User.display_name, BusinessMember.role)
        .join(BusinessMember, BusinessMember.user_id == User.id)
        .where(BusinessMember.business_id == business_id)
    )

    return {row.display_name: row.role for row in rows}


def read_changes():
    return [
        (item.action, item.user_id, item.subject_id, item.before, item.after)
        for item in db.session.scalars(
            db.select(BusinessChange).order_by(BusinessChange.id)
        )
    ]


def test_a_member_from_start_to_end(app, owner, path, ids, places):  # noqa: F811
    response = add(owner, path, "nobody", "manager")
    member = response.json["member"]
    assert response.status_code == 201
    assert member == {
        "user_id": ids["nobody"],
        "email": "nobody@demo.invalid",
        "role": "manager",
        "is_you": False,
    }
    # The new role counts with the next request.
    catalog = path.replace("members", "catalog")
    assert sign_in(app, "nobody").get(catalog).status_code == 200

    one = f"{path}/{ids['nobody']}"
    change = {"role": "staff", "seen_role": "manager"}
    assert owner.put(one, json=change).status_code == 204
    # A repeated request after a lost answer is fine, and changes nothing.
    assert owner.put(one, json=change).status_code == 204
    assert sign_in(app, "nobody").get(catalog).json == NOT_FOUND

    assert owner.delete(f"{one}?seen_role=staff").status_code == 204
    assert owner.delete(f"{one}?seen_role=staff").json == NOT_FOUND
    assert "nobody" not in read_roles(places["one"])
    assert read_changes() == [
        ("member_added", ids["owner"], ids["nobody"], None,
         {"role": "manager"}),
        ("member_changed", ids["owner"], ids["nobody"], {"role": "manager"},
         {"role": "staff"}),
        ("member_removed", ids["owner"], ids["nobody"], {"role": "staff"},
         None),
    ]


def test_the_team_is_listed_without_names(owner, path):
    answer = owner.get(path).json

    # An owner could look up the name behind any email otherwise.
    assert [set(item) for item in answer["members"]] == [
        {"user_id", "email", "role", "is_you"}
    ] * 4
    assert [
        item["email"] for item in answer["members"] if item["is_you"]
    ] == ["owner@demo.invalid"]
    assert not any("rival" in item["email"] for item in answer["members"])


@pytest.mark.parametrize("name", ["manager", "staff", "rival", "nobody"])
def test_only_owners_manage_the_team(app, path, ids, places, name):  # noqa: F811
    client = sign_in(app, name)
    before = read_roles(places["one"])
    one = f"{path}/{ids[name]}"

    for response in (
        client.get(path),
        add(client, path, "nobody", "owner"),
        # Not even for themselves.
        client.put(one, json={"role": "owner", "seen_role": name}),
        client.delete(f"{one}?seen_role={name}"),
    ):
        assert response.status_code == 404
        assert response.json == NOT_FOUND

    assert read_roles(places["one"]) == before


def test_people_of_another_business_are_not_found(owner, path, ids, places):  # noqa: F811
    for user_id in (ids["rival"], 999, 2**80):
        one = f"{path}/{user_id}"
        change = {"role": "staff", "seen_role": "owner"}
        assert owner.put(one, json=change).json == NOT_FOUND
        assert owner.delete(f"{one}?seen_role=owner").json == NOT_FOUND

    assert read_roles(places["two"]) == {"rival": "owner"}


def test_adding_twice(owner, path):
    assert add(owner, path, "nobody").status_code == 201
    assert add(owner, path, "NOBODY").status_code == 200

    response = add(owner, path, "nobody", "owner")
    assert response.status_code == 409
    assert "already in the team" in response.json["error"]["message"]
    assert len(read_changes()) == 1


def test_unknown_and_unfit_people_get_the_same_answer(owner, path):
    add_user("real", is_synthetic=False)
    answers = [add(owner, path, name) for name in ("who", "real")]

    assert [item.status_code for item in answers] == [400, 400]
    assert answers[0].json == answers[1].json


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {"email": "nobody@demo.invalid"},
        {"role": "staff"},
        {"email": 1, "role": "staff"},
        {"email": "x" * 256, "role": "staff"},
        {"email": "nobody@demo.invalid", "role": "admin"},
    ],
)
def test_other_bodies_are_refused(owner, path, body):
    response = owner.post(path, json=body)

    assert response.status_code == 400
    assert response.json["error"]["code"] == "invalid_member"


def test_a_role_that_changed_in_the_meantime(owner, path, ids, places):  # noqa: F811
    one = f"{path}/{ids['staff']}"
    change = {"role": "owner", "seen_role": "manager"}

    assert owner.put(one, json=change).status_code == 409
    assert owner.delete(f"{one}?seen_role=manager").status_code == 409
    assert read_roles(places["one"])["staff"] == "staff"


def test_the_last_owner_stays(app, owner, path, ids, places):  # noqa: F811
    both = f"{path}/{ids['both']}"
    own = f"{path}/{ids['owner']}"
    assert owner.delete(f"{both}?seen_role=owner").status_code == 204

    for response in (
        owner.delete(f"{own}?seen_role=owner"),
        owner.put(own, json={"role": "staff", "seen_role": "owner"}),
    ):
        assert response.status_code == 409
        assert "needs an owner" in response.json["error"]["message"]

    # With another owner, somebody can leave.
    manager = f"{path}/{ids['manager']}"
    change = {"role": "owner", "seen_role": "manager"}
    assert owner.put(manager, json=change).status_code == 204
    assert owner.delete(f"{own}?seen_role=owner").status_code == 204
    assert owner.get(path).json == NOT_FOUND
    assert read_roles(places["one"]) == {"manager": "owner", "staff": "staff"}


def test_a_team_has_a_largest_size(owner, path, monkeypatch):
    monkeypatch.setattr(team, "MAX_MEMBERS", 4)

    response = add(owner, path, "nobody")
    assert response.status_code == 409
    assert "up to 4 people" in response.json["error"]["message"]


# At the same time


def test_two_owners_can_not_remove_each_other(app, path, ids, places):  # noqa: F811
    names = ["owner", "both"]
    responses = at_once(
        app,
        2,
        lambda client, index: client.delete(
            f"{path}/{ids[names[1 - index]]}?seen_role=owner"
        ),
        names,
    )

    # The slower one is no owner anymore when it is their turn.
    assert sorted(item.status_code for item in responses) == [204, 404]
    owners = [
        name
        for name, role in read_roles(places["one"]).items()
        if role == "owner"
    ]
    assert len(owners) == 1


def test_owners_can_not_all_leave(app, path, ids, places):  # noqa: F811
    names = ["owner", "both", "manager", "staff"]

    for name in names[2:]:
        add_member(places["one"], f"{name}@demo.invalid", Role.OWNER)

    responses = at_once(
        app,
        4,
        lambda client, index: client.delete(
            f"{path}/{ids[names[index]]}?seen_role=owner"
        ),
        names,
    )

    assert sorted(item.status_code for item in responses) == [204] * 3 + [409]
    assert list(read_roles(places["one"]).values()) == ["owner"]


def test_the_same_person_added_at_the_same_time(app, path, places):  # noqa: F811
    responses = at_once(
        app, 8, lambda client, _: add(client, path, "nobody")
    )

    assert sorted(item.status_code for item in responses) == [200] * 7 + [201]
    assert read_roles(places["one"])["nobody"] == "staff"
    assert len(read_changes()) == 1


def test_a_closed_business_keeps_its_team(owner, path, places):  # noqa: F811
    db.session.get(Business, places["one"]).status = "closed"
    db.session.commit()

    assert add(owner, path, "nobody").json == NOT_FOUND
