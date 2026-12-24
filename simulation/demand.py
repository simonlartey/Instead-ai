"""What the people of the towns ask for, and when."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from random import Random
from typing import Any

from app.demand.choices import TimeWindow
from app.demand.models import EventType, Outcome
from simulation.profiles import LAST_DAY, Profile
from simulation.stories import Case


_HOURS = {
    None: range(9, 21),
    TimeWindow.MORNING: range(6, 11),
    TimeWindow.AFTERNOON: range(12, 17),
    TimeWindow.EVENING: range(17, 22),
    TimeWindow.LATE_NIGHT: range(21, 24),
}


@dataclass
class Draft:
    """One event before it has an ID."""

    town: str
    person: str
    occurred_at: datetime
    values: dict


def draft_case(
    chance: Random, case: Case, profile: Profile, people: dict
) -> list[Draft]:
    count = round(profile.events * case.share)
    group = chance.sample(people[case.town], max(8, count // 6))
    days = _choose_days(chance, case, profile, count)

    return [
        _draft_event(chance, case, chance.choice(group), day) for day in days
    ]


def _choose_days(
    chance: Random, case: Case, profile: Profile, count: int
) -> list[date]:
    days = [
        LAST_DAY - timedelta(days=back) for back in range(profile.weeks * 7)
    ]
    weights = [
        300 if day.weekday() in case.busy_days else 100 for day in days
    ]

    return chance.choices(days, weights, k=count)


def _draft_event(
    chance: Random, case: Case, person: str, day: date
) -> Draft:
    kind = chance.randrange(100)
    values: dict[str, Any] = {
        "category": case.category,
        "budget_cents": None,
        # A search names no other time. See describe_search.
        "time_window": (
            case.time_window
            if case.time_window == TimeWindow.LATE_NIGHT
            else None
        ),
        "needs": sorted(case.needs),
        "outcome": None,
    }

    if kind < 30:
        values["event_type"] = EventType.SEARCH_COMPLETED
    elif kind < 50:
        values["event_type"] = EventType.RESULT_FEEDBACK
        values["outcome"] = (
            Outcome.FOUND
            if chance.randrange(100) < case.found_percent
            else Outcome.NOT_FOUND
        )
    else:
        values["event_type"] = EventType.NEED_REQUESTED
        values["time_window"] = case.time_window
        values["budget_cents"] = case.budget_cents

    # Most people ask around the time when they want it.
    hours = (
        _HOURS[case.time_window]
        if chance.randrange(100) < 75
        else range(8, 23)
    )

    return Draft(
        town=case.town,
        person=person,
        occurred_at=_moment(chance, day, hours),
        values=values,
    )


def _moment(chance: Random, day: date, hours: range) -> datetime:
    return datetime.combine(
        day,
        time(
            chance.choice(hours),
            chance.randrange(60),
            chance.randrange(60),
        ),
    )
