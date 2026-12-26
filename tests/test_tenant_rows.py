"""The database hides the rows of other businesses, even from our mistakes."""

import runpy

import pytest
from flask import g
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from app.businesses.isolation import (
    BUSINESS_ROLE,
    leave_business,
    stay_in_business,
)
from app.businesses.members import add_member
from app.businesses.permissions import Role
from app.extensions import db
from app.models import LimitedOffer
from tests.conftest import MIGRATIONS, TEST_DATABASE_URL
from tests.test_business_access import sign_in
from tests.test_business_members import add_business, add_user
from tests.test_gap_decisions import area  # noqa: F401
from tests.test_limited_offers import add, body, owner, path  # noqa: F401
from tests.test_offer_claims import offer  # noqa: F401
from tests.test_offer_interest import people  # noqa: F401
from tests.test_offer_messages import deliver_all, listeners  # noqa: F401
from tests.test_offer_redemption import (  # noqa: F401
    code,
    guest,
    held,
    staff,
    use,
)
from tests.test_opportunity_api import load, shop  # noqa: F401


[RULES] = MIGRATIONS.glob("5e9d3c71ab84_*.py")
HIDDEN = sorted(runpy.run_path(str(RULES))["HIDDEN"])
# Everybody can see these in a shop, or they are about a whole area.
PUBLIC = {"business_locations"}
# The pages of a business have no right to these at all.
CLOSED = {"business_requests", "workspace_choices"}
WHO = "SELECT current_user"


def ask(statement, **values):
    return db.session.scalar(text(statement), values)


def count_rows(table):
    return ask(f"SELECT count(*) FROM {table}")


@pytest.fixture()
def rival(app, area):  # noqa: F811
    """Another business in the same area, with an owner."""

    rival = add_business(area.id, "Rival")
    add_user("rival")
    add_member(rival, "rival@demo.invalid", Role.OWNER)

    return rival


@pytest.fixture()
def full(app, area, shop, rival, listeners, offer, staff, code):  # noqa: F811
    """At least one row of the shop in each private table."""

    deliver_all()
    assert use(staff, shop, code).status_code == 200
    db.session.execute(
        text(
            "INSERT INTO offer_interests (offer_id, user_id, is_synthetic) "
            "SELECT :offer, id, true FROM users LIMIT 1 "
            "ON CONFLICT DO NOTHING"
        ),
        {"offer": offer["id"]},
    )
    db.session.commit()

    return offer


@pytest.fixture()
def enter(app):
    """Do what a request does after it was let in."""

    with app.test_request_context():
        yield stay_in_business

        leave_business()


# What a query without a business finds


def test_a_forgotten_filter_finds_nothing_of_others(full, shop, rival, enter):  # noqa: F811, E501
    everything = {table: count_rows(table) for table in HIDDEN}
    assert all(everything.values()), everything
    db.session.rollback()

    enter(shop)
    # Only the owner of the rival is missing.
    assert {table: count_rows(table) for table in HIDDEN} == {
        **everything,
        "business_members": everything["business_members"] - 1,
    }
    leave_business()

    enter(rival)
    assert {table: count_rows(table) for table in HIDDEN} == {
        **dict.fromkeys(HIDDEN, 0),
        "business_members": 1,
    }


def test_nothing_without_a_business(full, enter):
    ask("SELECT set_config('role', :role, true)", role=BUSINESS_ROLE)

    assert not any(count_rows(table) for table in HIDDEN)


def test_no_row_is_written_for_others(full, shop, rival, enter):  # noqa: F811
    enter(rival)
    offers = db.session.execute(db.update(LimitedOffer).values(title="Mine"))
    assert offers.rowcount == 0

    enter(shop)

    for statement in (
        # A new row of the rival, and an own one that is given to it.
        "INSERT INTO business_members (business_id, user_id, role, "
        "is_synthetic, created_at) SELECT :rival, id, 'staff', true, now() "
        "FROM users WHERE email = 'staff@demo.invalid'",
        "UPDATE limited_offers SET business_id = :rival",
    ):
        with pytest.raises(DBAPIError, match="row-level security"):
            with db.session.begin_nested():
                db.session.execute(text(statement), {"rival": rival})


@pytest.mark.parametrize(
    "table",
    [
        *CLOSED,
        "consumer_requests",
        "demand_events",
        "message_agreements",
        "saved_places",
    ],
)
def test_private_rows_of_people_are_out_of_reach(enter, shop, table):  # noqa: F811, E501
    enter(shop)

    with pytest.raises(DBAPIError, match="permission denied"):
        count_rows(table)


def test_each_table_with_a_business_is_hidden():
    """A new table has to choose: hidden, public or closed on purpose."""

    owned = {
        table.name
        for table in db.metadata.sorted_tables
        if "business_id" in table.columns
    }
    of_offers = {
        table.name
        for table in db.metadata.sorted_tables
        if "offer_id" in table.columns
    }

    assert owned | of_offers == {*HIDDEN, *PUBLIC, *CLOSED}


# How long it lasts


def test_it_lasts_for_the_whole_request(full, rival, enter):
    me = ask(WHO)
    enter(rival)

    for end in (db.session.commit, db.session.rollback, db.session.remove):
        assert ask(WHO) == BUSINESS_ROLE
        assert count_rows("limited_offers") == 0
        end()

    leave_business()
    assert ask(WHO) == me
    assert "only_business_id" not in g


def test_the_next_one_with_the_connection_starts_fresh(app, shop):  # noqa: F811, E501
    def read_connection():
        with app.app_context():
            return tuple(
                db.session.execute(
                    text(
                        "SELECT pg_backend_pid(), current_user, coalesce("
                        "current_setting('app.business_id', true), '')"
                    )
                ).one()
            )

    # One connection, so everybody gets the same one.
    db.session.remove()
    db.engine.dispose()
    before = read_connection()

    with app.test_request_context():
        stay_in_business(shop)
        assert ask("SELECT pg_backend_pid()") == before[0]
        assert ask(WHO) == BUSINESS_ROLE
        leave_business()

    assert read_connection() == before


def test_a_request_that_fails_leaves_nothing(app, owner, shop, monkeypatch):  # noqa: F811, E501
    def fail(*_):
        raise RuntimeError

    monkeypatch.setattr("app.routes.api.business_team.list_team", fail)
    app.config["PROPAGATE_EXCEPTIONS"] = False
    seen = owner.get(f"/api/v1/businesses/{shop}/members")

    assert seen.status_code == 500
    assert ask(WHO) != BUSINESS_ROLE


# The routes


def test_a_route_that_forgets_the_business(app, full, owner, shop, rival, monkeypatch):  # noqa: F811, E501
    """Break the code on purpose. The database still keeps them apart."""

    monkeypatch.setattr(
        "app.routes.api.business_offers.list_offers",
        lambda business: db.session.scalars(db.select(LimitedOffer)).all(),
    )

    def list_ids(client, business):
        answer = client.get(f"/api/v1/businesses/{business}/offers")
        return [offer["id"] for offer in answer.json["offers"]]

    assert list_ids(owner, shop) == [full["id"]]
    assert list_ids(sign_in(app, "rival"), rival) == []


def test_other_roles_see_what_they_saw(full):
    """The rules name one role. The app and the workers keep their rights."""

    engine = create_engine(TEST_DATABASE_URL)

    with engine.connect() as connection:
        rules = connection.execute(
            text(
                "SELECT tablename, policyname, permissive, roles::text[] "
                "FROM pg_policies ORDER BY tablename, policyname"
            )
        ).all()
        assert not inspect(connection).get_table_comment("users")["text"]

    engine.dispose()

    assert [tuple(rule) for rule in rules] == [
        rule
        for table in HIDDEN
        for rule in (
            (table, "everybody", "PERMISSIVE", ["public"]),
            (table, "own_business", "RESTRICTIVE", [BUSINESS_ROLE]),
        )
    ]
