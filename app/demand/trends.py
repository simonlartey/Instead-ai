"""How the demand of an area changes from week to week.

A week is made only from numbers that the report of single days shows
already, so nothing can be learned here that is not known there. It
counts signs of demand and not people: who asks on two days counts
twice.

There is no forecast, because none was clearly better than "the same as
last week". See docs/evaluation.md.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
from math import sqrt
from zoneinfo import ZoneInfo

from sqlalchemy import Date, DateTime, cast, distinct, func, select

from app.demand.choices import Category
from app.demand.models import Community, DemandTotal
from app.demand.totals import FORMULA_VERSION, TOTAL_DAYS
from app.extensions import db


WEEK = timedelta(days=7)

# The last week is compared with the average of those before it.
WEEKS_BEFORE = 3

# With fewer signs a week, chance alone moves the number too much.
ENOUGH_A_WEEK = 20

# How far a week must be from the average, in steps of chance.
CLEAR_STEPS = 2.5


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"
    STEADY = "steady"
    # Too few whole weeks, or too few signs of demand in them.
    NOT_ENOUGH_DATA = "not_enough_data"


@dataclass(frozen=True)
class Trend:
    direction: Direction
    # The change against the weeks before, empty without enough data.
    change_percent: int | None = None


def read_weeks(
    community: Community, now: datetime | None = None
) -> dict[Category, list[int]]:
    """
    Return the signs of demand in each whole week, the newest last.

    Weeks go from Monday to Sunday. They end where a day of the area is
    missing, because nobody knows if it was quiet or not counted.
    """

    now = now or datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo(community.time_zone)).date()
    this_monday = today - timedelta(days=today.weekday())
    minimum = community.minimum_group_size
    # Adding up in the database, because there are thousands of totals.
    monday_of = cast(
        func.date_trunc("week", cast(DemandTotal.day, DateTime)), Date
    )
    totals = db.session.execute(
        select(
            monday_of,
            DemandTotal.category,
            # Rounded down like each number in the report.
            func.sum(DemandTotal.people // minimum * minimum),
            func.array_agg(distinct(DemandTotal.day)),
        )
        .where(
            DemandTotal.community_id == community.id,
            DemandTotal.people >= minimum,
            DemandTotal.formula_version == FORMULA_VERSION,
            DemandTotal.day < this_monday,
            DemandTotal.day >= today - timedelta(days=TOTAL_DAYS),
        )
        .group_by(monday_of, DemandTotal.category)
    ).all()
    days: dict[date, set[date]] = defaultdict(set)
    signs: dict[tuple[str, date], int] = defaultdict(int)

    for monday, category, people, seen in totals:
        days[monday].update(seen)
        signs[category, monday] = people

    mondays: list[date] = []
    monday = this_monday - WEEK

    while len(days[monday]) == 7:
        mondays.insert(0, monday)
        monday -= WEEK

    return {
        category: [signs[category, monday] for monday in mondays]
        for category in Category
    }


def judge_trend(weeks: Sequence[int]) -> Trend:
    """Compare the last week with those before it."""

    if len(weeks) <= WEEKS_BEFORE:
        return Trend(Direction.NOT_ENOUGH_DATA)

    *before, last = weeks[-WEEKS_BEFORE - 1 :]
    usual = sum(before) / WEEKS_BEFORE

    if usual < ENOUGH_A_WEEK:
        return Trend(Direction.NOT_ENOUGH_DATA)

    # What chance does to a count, and to an average of a few counts.
    step = sqrt(usual * (1 + 1 / WEEKS_BEFORE))
    direction = Direction.STEADY

    if abs(last - usual) > CLEAR_STEPS * step:
        direction = Direction.UP if last > usual else Direction.DOWN

    return Trend(direction, round(100 * (last - usual) / usual))


def describe_trend(weeks: Sequence[int]) -> str:
    trend = judge_trend(weeks)

    if trend.direction == Direction.NOT_ENOUGH_DATA:
        return "not enough data"

    return f"{trend.direction}, at least {weeks[-1]} signs last week"
