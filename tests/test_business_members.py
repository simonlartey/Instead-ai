"""The people of a business: service, database and commands."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.businesses.members import (
    BusinessNotFoundError,
    MemberError,
    add_member,
    find_membership,
    list_memberships,
    remove_member,
)
from app.businesses.permissions import Permission, Role, list_permissions
from app.extensions import db
from app.models import Business, BusinessMember, User
from tests.test_demand_api import add_community


def add_business(area, name, **values):
    business = Business(
        **{
            "community_id": area,
            "is_synthetic": True,
            "name": name,
            **values,
        }
    )
    db.session.add(business)
    db.session.commit()

    return business.id


def add_user(name, is_synthetic=True):
    user = User(
        email=f"{name}@demo.invalid",
        display_name=name,
        is_synthetic=is_synthetic,
    )
    db.session.add(user)
    db.session.commit()

    return user.id


@pytest.fixture()
def places(app):
    """Two businesses in one area, one in another, and their people."""

    with app.app_context():
        area = add_community("Town", is_synthetic=True)
        other = add_community("Other town", is_synthetic=True)
        ids = {
            "one": add_business(area, "One"),
            "two": add_business(area, "Two"),
            "far": add_business(other, "Far"),
        }

        for name in ("owner", "manager", "staff", "rival", "both", "nobody"):
            add_user(name)

        for business, name, role in (
            ("one", "owner", Role.OWNER),
            ("one", "manager", Role.MANAGER),
            ("one", "staff", Role.STAFF),
            ("two", "rival", Role.OWNER),
            ("one", "both", Role.OWNER),
            ("far", "both", Role.STAFF),
        ):
            add_member(ids[business], f"{name}@demo.invalid", role)

        yield ids


def test_the_service_checks_the_permission(places):
    see = Permission.SEE_OPPORTUNITIES
    users = {
        user.display_name: user.id for user in db.session.scalars(
            db.select(User)
        )
    }

    assert find_membership(users["owner"], places["one"], see).role == "owner"

    for name, business in (
        ("staff", "one"), ("rival", "one"), ("owner", "two"), ("both", "far")
    ):
        with pytest.raises(BusinessNotFoundError):
            find_membership(users[name], places[business], see)

    assert list_memberships(users["nobody"]) == []


def test_an_unknown_role_may_do_nothing():
    assert list_permissions("admin") == frozenset()
    assert list_permissions("staff") == {Permission.REDEEM_OFFERS}


def test_only_known_people_of_the_same_kind_are_added(places):
    add_user("real", is_synthetic=False)

    for business_id, email, message in (
        (999, "owner@demo.invalid", "no business"),
        (places["one"], "who@demo.invalid", "signed in"),
        (places["one"], "real@demo.invalid", "Invented people"),
    ):
        with pytest.raises(MemberError, match=message):
            add_member(business_id, email, Role.OWNER)

    with pytest.raises(MemberError, match="not in this business"):
        remove_member(places["two"], "owner@demo.invalid")


# Database


@pytest.mark.parametrize("is_synthetic", [True, False])
def test_the_database_keeps_real_and_invented_apart(places, is_synthetic):
    real = add_user("real", is_synthetic=False)
    db.session.add(
        BusinessMember(
            business_id=places["one"],
            user_id=real,
            is_synthetic=is_synthetic,
            role="owner",
        )
    )

    with pytest.raises(IntegrityError):
        db.session.flush()

    db.session.rollback()


@pytest.mark.parametrize("values", [{"role": "admin"}, {"role": None}])
def test_the_database_refuses_other_roles(places, values):
    member = db.session.scalars(db.select(BusinessMember)).first()

    for name, value in values.items():
        setattr(member, name, value)

    with pytest.raises(IntegrityError):
        db.session.flush()

    db.session.rollback()


def test_a_person_is_in_a_business_once(places):
    row = db.session.scalars(db.select(BusinessMember)).first()
    values = {
        "business_id": row.business_id,
        "user_id": row.user_id,
        "is_synthetic": True,
        "role": "owner",
    }

    with pytest.raises(IntegrityError):
        db.session.execute(db.insert(BusinessMember).values(**values))

    db.session.rollback()


def test_members_go_with_their_business_and_account(places):
    db.session.execute(
        db.delete(Business).where(Business.id == places["one"])
    )
    db.session.execute(
        db.delete(User).where(User.email == "rival@demo.invalid")
    )
    db.session.commit()

    left = db.session.scalars(db.select(BusinessMember.business_id)).all()
    assert left == [places["far"]]


# Commands


def test_the_commands(app, places):
    def run(*args):
        return app.test_cli_runner().invoke(args=["business", *args])

    one = str(places["one"])
    assert run("add-member", one, "nobody@demo.invalid", "--role",
               "manager").output == "Added: manager.\n"
    assert run("add-member", one, "nobody@demo.invalid", "--role",
               "staff").output == "Changed: staff.\n"
    assert "  staff: nobody@demo.invalid" in run("list").output
    assert run("remove-member", one,
               "nobody@demo.invalid").output == "Removed.\n"
    assert run("remove-member", one, "nobody@demo.invalid").exit_code == 1
    assert run("add-member", "999", "nobody@demo.invalid", "--role",
               "staff").exit_code == 1
    assert run("add-member", one, "nobody@demo.invalid", "--role",
               "admin").exit_code == 2
