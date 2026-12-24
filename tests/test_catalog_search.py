import json

import pytest
from sqlalchemy import func, select, text

from app.catalog.facts import (
    Answer,
    Fact,
    Reason,
    fits_budget,
    is_available,
    meets_need,
)
from app.catalog.geography import make_point
from app.catalog.search import find_offers
from app.extensions import db
from app.models import BusinessLocation
from app.startup import StartupError, check_settings
from tests.catalog_helpers import (
    CENTER,
    add_location,
    add_offer,
    make_offer,
)
from tests.conftest import TestConfig
from tests.test_demand_api import add_community


OLD = Fact(Answer.UNKNOWN, Reason.OLD)
NOT_GIVEN = Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)


@pytest.fixture()
def context(app):
    with app.app_context():
        yield


@pytest.fixture()
def area(context):
    return add_community()


def find(area, meters, category="meals", **center):
    return find_offers(
        area, category, within_meters=meters, **{**CENTER, **center}
    )


# Distance


def test_the_limit_is_part_of_the_distance(area):
    location = add_location(area, latitude=44.51, longitude=-69.61)
    add_offer(location)
    distance = db.session.scalar(
        select(
            func.ST_Distance(
                BusinessLocation.point, make_point(**CENTER)
            )
        )
    )

    assert 1300 < distance < 1400
    [found] = find(area, distance)
    assert found.distance_meters == distance
    assert find(area, distance - 0.01) == []


def test_the_nearest_offer_comes_first(area):
    for latitude, name in ((44.52, "Far"), (44.501, "Near"), (45, "Too far")):
        add_offer(add_location(area, name=name, latitude=latitude))

    assert [item.business_name for item in find(area, 5000)] == ["Near", "Far"]


def test_only_open_businesses_of_the_area_are_found(area):
    other = add_community("Overlapping")
    add_offer(add_location(other))
    add_offer(add_location(area, status="closed"))
    add_offer(add_location(area), category="coffee")

    assert find(area, 5000) == []
    assert len(find(area, 5000, category="coffee")) == 1


def test_old_and_missing_information_is_still_found(area):
    add_offer(add_location(area, hours_age=None), age=500)

    [found] = find(area, 10)
    assert found.offer.price_cents is None


def test_the_index_is_used_for_many_places(area):
    add_location(area)
    db.session.execute(
        text(
            "INSERT INTO business_locations "
            "(business_id, is_synthetic, latitude, longitude) "
            "SELECT b.id, false, 44 + random(), -70 + random() "
            "FROM businesses b, generate_series(1, 5000)"
        )
    )
    db.session.execute(text("ANALYZE business_locations"))
    plan = db.session.execute(
        text(
            "EXPLAIN (FORMAT JSON) SELECT id FROM business_locations "
            "WHERE ST_DWithin(point, "
            "geography(ST_SetSRID(ST_MakePoint(-69.6, 44.5), 4326)), 1000)"
        )
    ).scalar_one()
    assert "ix_business_locations_point" in json.dumps(plan)


# Yes, no or not known


def test_confirmed_facts_are_answered(context):
    offer = make_offer(
        1,
        price_cents=1500,
        availability="available",
        needs_met=["quiet"],
        needs_not_met=["wifi"],
    )

    assert is_available(offer) == Fact(Answer.YES, Reason.CONFIRMED)
    assert meets_need(offer, "quiet") == Fact(Answer.YES, Reason.CONFIRMED)
    assert meets_need(offer, "wifi") == Fact(Answer.NO, Reason.CONFIRMED)
    assert fits_budget(offer, 1500) == Fact(Answer.YES, Reason.WITHIN_BUDGET)
    assert fits_budget(offer, 1499) == Fact(Answer.NO, Reason.OVER_BUDGET)

    offer.availability = "unavailable"
    assert is_available(offer).answer == Answer.NO

    offer.price_cents = 0
    assert fits_budget(offer, 1000).answer == Answer.YES


def test_missing_information_is_not_a_no(context):
    offer = make_offer(1)

    assert is_available(offer) == NOT_GIVEN
    assert meets_need(offer, "quiet") == NOT_GIVEN
    assert fits_budget(offer, 1000) == NOT_GIVEN


def test_old_information_is_neither_yes_nor_no(app, context):
    values = {
        "price_cents": 1500,
        "availability": "unavailable",
        "needs_met": ["quiet"],
        "needs_not_met": ["wifi"],
    }
    old, recent = (make_offer(1, age=age, **values) for age in (91, 89))

    for need in ("quiet", "wifi"):
        assert meets_need(old, need) == OLD
        assert meets_need(recent, need) != OLD

    assert is_available(old) == OLD
    assert fits_budget(old, 1000) == fits_budget(old, 2000) == OLD
    assert is_available(recent).answer == Answer.NO

    app.config["CATALOG_FRESH_DAYS"] = 10
    assert is_available(recent) == OLD


def test_a_date_in_the_future_is_not_believed(context):
    offer = make_offer(1, age=-2, availability="available")

    assert is_available(offer) == Fact(Answer.UNKNOWN, Reason.IN_THE_FUTURE)
    offer = make_offer(1, age=-0.5, availability="available")
    assert is_available(offer).answer == Answer.YES


def test_the_age_must_be_a_day_or_more():
    config = {
        "SQLALCHEMY_DATABASE_URI": TestConfig.SQLALCHEMY_DATABASE_URI,
        "CATALOG_FRESH_DAYS": 0,
    }

    with pytest.raises(StartupError, match="CATALOG_FRESH_DAYS"):
        check_settings(config)
