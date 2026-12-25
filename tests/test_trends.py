"""Weekly demand and its trend."""

from datetime import date, datetime, timedelta, timezone

import pytest

from app.demand.choices import Category
from app.demand.trends import (
    Direction,
    Trend,
    describe_trend,
    judge_trend,
    read_weeks,
)
from app.extensions import db
from app.models import Community, DemandTotal
from tests.test_demand_api import add_community


# A Wednesday. The last whole week starts on the 14th.
NOW = datetime(2026, 12, 23, 13, tzinfo=timezone.utc)
MONDAY = date(2026, 12, 14)


@pytest.fixture()
def area(app):
    with app.app_context():
        yield db.session.get_one(Community, add_community(is_synthetic=True))


def save(area, first_day, days=7, people=7, category="meals", **values):
    db.session.add_all(
        DemandTotal(
            community_id=area.id,
            day=first_day + timedelta(days=number),
            category=category,
            people=people,
            **{
                "time_window": "any",
                "signal": "searched",
                "formula_version": 1,
                **values,
            },
        )
        for number in range(days)
    )
    db.session.commit()


def meals(area, now=NOW):
    return read_weeks(area, now)[Category.MEALS]


def test_weeks_add_only_numbers_that_the_report_shows(area):
    save(area, MONDAY)
    save(area, MONDAY, people=11, signal="requested")
    # Too few people, so it must have no effect.
    save(area, MONDAY, people=4, signal="not_found")

    assert meals(area) == [7 * 5 + 7 * 10]
    assert read_weeks(area, NOW)[Category.COFFEE] == [0]


def test_small_totals_look_the_same_as_none(area):
    save(area, MONDAY)
    before = read_weeks(area, NOW)
    save(area, MONDAY, people=4, category="coffee")

    assert read_weeks(area, NOW) == before


def test_only_whole_weeks_count(area):
    save(area, MONDAY - timedelta(days=7), days=16)

    assert meals(area) == [35, 35]
    # On Sunday the week is not over yet.
    assert meals(area, NOW - timedelta(days=3)) == [35]


def test_a_missing_day_ends_the_history(area):
    save(area, MONDAY, category="coffee")
    save(area, MONDAY - timedelta(days=7), days=6)
    save(area, MONDAY - timedelta(days=14))

    # Nobody asked for anything in the area on that day.
    assert meals(area) == [0]


def test_another_formula_is_not_compared(area):
    save(area, MONDAY)
    save(area, MONDAY - timedelta(days=7), formula_version=2)

    assert meals(area) == [35]


@pytest.mark.parametrize(
    ("weeks", "expected"),
    [
        ([40, 40, 40, 40], Trend(Direction.STEADY, 0)),
        ([40, 40, 40, 55], Trend(Direction.STEADY, 38)),
        ([40, 40, 40, 60], Trend(Direction.UP, 50)),
        ([40, 40, 40, 20], Trend(Direction.DOWN, -50)),
        # Only the last weeks count.
        ([400, 40, 40, 40, 40], Trend(Direction.STEADY, 0)),
        ([40, 40, 40], Trend(Direction.NOT_ENOUGH_DATA)),
        ([15, 15, 15, 90], Trend(Direction.NOT_ENOUGH_DATA)),
        ([], Trend(Direction.NOT_ENOUGH_DATA)),
    ],
)
def test_a_trend_needs_more_than_chance(weeks, expected):
    assert judge_trend(weeks) == expected


def test_the_words():
    assert describe_trend([40, 40, 40, 45]) == (
        "steady, at least 45 signs last week"
    )
    assert describe_trend([40, 40]) == "not enough data"


def test_the_command(area, app):
    output = app.test_cli_runner().invoke(args=["demand", "trends"]).output

    assert "Food and meals: not enough data" in output
