"""What the database accepts, whatever the app does."""

from datetime import time

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Business, OpeningInterval
from tests.catalog_helpers import add_location, days_ago, make_offer
from tests.test_demand_api import add_community


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


@pytest.fixture()
def area(context):
    return add_community()


@pytest.fixture()
def location(area):
    return add_location(area)


def refuse(item, rule):
    db.session.add(item)

    with pytest.raises(IntegrityError, match=rule):
        db.session.commit()

    db.session.rollback()


@pytest.mark.parametrize("is_synthetic", (True, False))
def test_real_and_invented_data_are_never_mixed(context, is_synthetic):
    area = add_community(is_synthetic=is_synthetic)

    refuse(
        Business(
            community_id=area, is_synthetic=not is_synthetic, name="Other"
        ),
        "fk_businesses_community",
    )

    location = add_location(area, is_synthetic=is_synthetic)
    refuse(
        make_offer(location, is_synthetic=not is_synthetic),
        "fk_catalog_offerings_location",
    )


def test_a_real_area_refuses_simulated_offers(location):
    refuse(
        make_offer(location, source="simulator"),
        "ck_catalog_offerings_simulator",
    )


@pytest.mark.parametrize(
    ("values", "rule"),
    (
        ({"category": "hats"}, "category"),
        ({"source": "google"}, "source"),
        ({"availability": "maybe"}, "availability"),
        ({"price_cents": -1}, "price"),
        ({"currency": "EUR"}, "currency"),
        ({"needs_met": ["cheap"]}, "needs"),
        ({"needs_met": ["quiet"], "needs_not_met": ["quiet"]}, "needs"),
    ),
)
def test_impossible_offers_are_refused(location, values, rule):
    refuse(make_offer(location, **values), f"ck_catalog_offerings_{rule}")


@pytest.mark.parametrize(
    ("values", "rule"),
    (
        ({"latitude": 91}, "point"),
        ({"latitude": float("nan")}, "point"),
        ({"longitude": -181}, "point"),
        ({"service_radius_meters": -5}, "radius"),
    ),
)
def test_impossible_locations_are_refused(area, values, rule):
    with pytest.raises(IntegrityError, match=f"ck_business_locations_{rule}"):
        add_location(area, **values)

    db.session.rollback()


def test_names_can_repeat_only_for_real_businesses(context):
    real, invented = add_community(), add_community("Town", is_synthetic=True)
    add_location(real)
    add_location(real)
    add_location(invented, is_synthetic=True)

    with pytest.raises(IntegrityError, match="uq_businesses_invented_name"):
        add_location(invented, is_synthetic=True)

    db.session.rollback()


@pytest.mark.parametrize(
    "spans",
    (
        ["09:00-12:00", "11:00-14:00"],
        ["18:00-02:00", "23:00-23:30"],
        ["closed", "09:00-12:00"],
        ["closed", "closed"],
        ["00:00-00:00", "09:00-12:00"],
    ),
)
def test_hours_that_contradict_each_other_are_refused(area, spans):
    with pytest.raises(IntegrityError, match="ex_opening_intervals_overlap"):
        add_location(area, hours={1: spans})

    db.session.rollback()

    with pytest.raises(IntegrityError, match="ex_opening_exceptions_overlap"):
        add_location(area, exceptions={days_ago(0).date(): spans})

    db.session.rollback()


def test_hours_that_only_touch_are_accepted(area):
    # The first evening also runs into a day that is marked as closed.
    hours = {0: ["09:00-12:00", "12:00-14:00", "20:00-02:00"], 1: ["closed"]}
    add_location(area, hours=hours)
    add_location(area, hours=hours)


@pytest.mark.parametrize(
    ("values", "rule"),
    (
        ({"weekday": 7}, "weekday"),
        ({"opens": time(9)}, "hours"),
    ),
)
def test_impossible_hours_are_refused(location, values, rule):
    refuse(
        OpeningInterval(**{"location_id": location, "weekday": 0, **values}),
        f"ck_opening_intervals_{rule}",
    )
