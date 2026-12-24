"""Whether the catalog covers one need, and why."""

from datetime import date, timedelta

import pytest

from app.catalog.facts import Answer, Reason
from app.demand.choices import Category, Need, TimeWindow
from app.extensions import db
from app.gaps.supply import WEEKDAYS, WEEKEND, Cover, Wish, check_supply
from app.models import Community
from tests.catalog_helpers import add_location, add_offer
from tests.test_demand_api import add_community


EVERY_DAY = dict.fromkeys(range(7), ["17:00-23:00"])
DINNER = Wish(
    Category.MEALS,
    WEEKDAYS,
    TimeWindow.EVENING,
    2000,
    (Need.VEGETARIAN,),
)
GOOD = {
    "availability": "available",
    "price_cents": 1500,
    "needs_met": ["vegetarian"],
}


@pytest.fixture()
def area(app):
    with app.app_context():
        yield db.session.get(Community, add_community())


def add(area, *, hours=EVERY_DAY, location=None, **offer):
    place = add_location(area.id, hours=hours, **(location or {}))

    return add_offer(place, **{**GOOD, **offer})


def problems(offer):
    return {name: fact.reason for name, fact in offer.problems.items()}


def test_an_offer_that_fits_covers_the_need(area):
    offer = add(area)
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.FULL
    assert supply.covered_weekdays == WEEKDAYS
    assert supply.known_offers == 1
    [checked] = supply.offers
    assert checked.offering_id == offer.id
    assert checked.problems == {}


@pytest.mark.parametrize(
    ("values", "problem"),
    [
        ({"price_cents": 2500}, {"price": Reason.OVER_BUDGET}),
        ({"availability": "unavailable"}, {"available": Reason.CONFIRMED}),
        (
            {"needs_met": [], "needs_not_met": ["vegetarian"]},
            {"vegetarian": Reason.CONFIRMED},
        ),
    ],
)
def test_a_condition_that_fails_is_a_known_no(area, values, problem):
    add(area, **values)
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.NONE
    assert problems(supply.offers[0]) == problem
    assert supply.unknown_weekdays == ()


@pytest.mark.parametrize(
    ("values", "problem"),
    [
        ({"price_cents": None}, {"price": Reason.NOT_GIVEN}),
        ({"availability": "unknown"}, {"available": Reason.NOT_GIVEN}),
        ({"needs_met": []}, {"vegetarian": Reason.NOT_GIVEN}),
        (
            {"age": 500},
            dict.fromkeys(("available", "vegetarian", "price"), Reason.OLD),
        ),
    ],
)
def test_missing_or_old_information_is_not_a_no(area, values, problem):
    add(area, **values)
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.UNKNOWN
    assert problems(supply.offers[0]) == problem
    assert supply.known_offers == 0
    assert supply.unknown_weekdays == WEEKDAYS


def test_an_empty_catalog_is_not_known(area):
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.UNKNOWN
    assert supply.unknown_weekdays == WEEKDAYS


def test_a_clear_no_counts_more_than_what_is_missing(area):
    add(area, price_cents=2500, needs_met=[])

    assert check_supply(area, DINNER).cover == Cover.NONE


def test_one_offer_that_might_fit_leaves_it_open(area):
    add(area, price_cents=2500)
    add(area, price_cents=None, location={"name": "No price"})
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.UNKNOWN
    assert supply.known_offers == 1


def test_some_days_can_be_covered(area):
    weekend = Wish(Category.MEALS, WEEKEND, TimeWindow.EVENING)
    hours = {**EVERY_DAY, 6: ["closed"], 0: ["closed"]}
    add(area, hours=hours)
    supply = check_supply(area, weekend)

    assert supply.cover == Cover.SOME_DAYS
    assert supply.covered_weekdays == (5,)
    assert supply.unknown_weekdays == ()
    assert supply.offers[0].fits == {5: Answer.YES, 6: Answer.NO}
    assert problems(supply.offers[0]) == {"open_6": Reason.CLOSED}

    # Another one, and nobody knows whether it is open on Sundays.
    add(area, hours={5: ["closed"]}, location={"name": "Other"})
    assert check_supply(area, weekend).unknown_weekdays == (6,)


def test_two_offers_can_cover_the_days_together(area):
    add(area, hours={**EVERY_DAY, 6: ["closed"], 0: ["closed"]})
    add(
        area,
        hours={**EVERY_DAY, 4: ["closed"], 5: ["closed"]},
        location={"name": "Other"},
    )
    weekend = Wish(Category.MEALS, WEEKEND, TimeWindow.EVENING)

    assert check_supply(area, weekend).cover == Cover.FULL


def test_an_offer_can_be_too_far_away(area):
    # 0.06 degrees of latitude are about 6.7 km.
    add(area, location={"latitude": 44.56})
    supply = check_supply(area, DINNER)

    assert supply.cover == Cover.FAR_AWAY
    assert supply.covered_weekdays == ()
    assert 6_000 < supply.offers[0].distance_meters < 7_000


def test_a_holiday_does_not_change_a_usual_week(area):
    first = date(2026, 6, 1)
    closed = {first + timedelta(days=day): ["closed"] for day in range(7)}
    add(area, location={"exceptions": closed})

    assert check_supply(area, DINNER).cover == Cover.FULL


def test_without_a_time_the_hours_do_not_matter(area):
    add(area, hours=None, location={"hours_age": None})

    assert (
        check_supply(area, Wish(Category.MEALS, WEEKDAYS)).cover == Cover.FULL
    )
    assert check_supply(area, DINNER).cover == Cover.UNKNOWN
