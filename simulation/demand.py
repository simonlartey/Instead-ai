"""What the people of the towns ask for, and when."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from random import Random
from typing import Any

from app.demand.choices import Category, TimeWindow
from app.demand.models import EventType, Outcome
from simulation.phrases import (
    Phrase,
    fill_template,
    list_sentences,
    mistype,
)
from simulation.profiles import LAST_DAY, RECENT_DAYS, Profile
from simulation.stories import Case, Split


# Counted back from the last day.
LOST_DAYS = (11, 12)
SPIKE_DAY = 18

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
    phrase: Phrase | None
    text: str | None
    split: str
    case: str | None = None
    can_mix_up: bool = False
    is_repeat: bool = False


def draft_case(
    chance: Random, case: Case, profile: Profile, people: dict
) -> list[Draft]:
    if case.few_people:
        count = case.few_people * 3
        group = chance.sample(people[case.town], case.few_people)
    else:
        count = round(profile.events * case.share)
        group = chance.sample(people[case.town], max(8, count // 6))

    days = _choose_days(chance, case, profile, count)
    drafts = [
        _draft_event(chance, case, chance.choice(group), day) for day in days
    ]

    if "one_person_repeats" in case.happens:
        day = LAST_DAY - timedelta(days=8)
        drafts += [
            _draft_event(chance, case, group[0], day, is_repeat=True)
            for _ in range(max(12, count // 20))
        ]

    if "season" in case.happens:
        lost = {LAST_DAY - timedelta(days=back) for back in LOST_DAYS}
        drafts = [
            draft for draft in drafts if draft.occurred_at.date() not in lost
        ]

    return drafts


def _choose_days(
    chance: Random, case: Case, profile: Profile, count: int
) -> list[date]:
    days = [
        LAST_DAY - timedelta(days=back) for back in range(profile.weeks * 7)
    ]
    weights = []

    for back, day in enumerate(days):
        weight = 0

        if day.weekday() in case.days:
            weight = 300 if day.weekday() in case.busy_days else 100

        if "season" in case.happens:
            # Rises to twice as much in the middle, and falls again.
            middle = profile.weeks * 7 // 2
            weight = weight * (2 * middle - abs(back - middle)) // middle

        if "spike" in case.happens and back == SPIKE_DAY:
            weight *= 8

        if case.few_people and back >= RECENT_DAYS:
            weight = 0

        weights.append(weight)

    return chance.choices(days, weights, k=count)


def _draft_event(
    chance: Random,
    case: Case,
    person: str,
    day: date,
    is_repeat: bool = False,
) -> Draft:
    kind = 0 if is_repeat else chance.randrange(100)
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
    phrase = text = None

    if kind < 30:
        values["event_type"] = EventType.SEARCH_COMPLETED
    elif kind < 50:
        values["event_type"] = EventType.RESULT_FEEDBACK
        values["outcome"] = (
            Outcome.FOUND
            if chance.randrange(100) < case.found_percent
            else Outcome.NOT_FOUND
        )
    elif kind < 70:
        values["event_type"] = EventType.NEED_REQUESTED
        values["time_window"] = case.time_window
        values["budget_cents"] = case.budget_cents
    else:
        phrase = fill_template(
            chance,
            case.split,
            case.subject,
            category=case.category,
            time_window=case.time_window,
            dollars=case.dollars,
        )
        text = phrase.text

        if chance.randrange(100) < 10:
            text = mistype(chance, text)

        values |= _WRITTEN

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
        phrase=phrase,
        text=text,
        split=case.split,
        case=case.id,
        can_mix_up="mixed_up" in case.happens,
        is_repeat=is_repeat,
    )


# What the event of a sentence says. Reading the sentence is the work of
# the system, so the event must not give the answer away.
_WRITTEN: dict[str, Any] = {
    "event_type": EventType.NEED_REQUESTED,
    "category": Category.OTHER,
    "budget_cents": None,
    "time_window": None,
    "needs": [],
}


def draft_noise(
    chance: Random,
    split: Split,
    town: str,
    profile: Profile,
    people: list[str],
) -> list[Draft]:
    """Write every sentence, some with mistakes and some twice."""

    sentences = list_sentences(split)

    if profile.sentences is not None:
        sentences = chance.sample(sentences, profile.sentences)

    drafts = []

    for phrase in sentences:
        for person in chance.sample(people, profile.writers):
            text = phrase.text

            if chance.randrange(100) < 25:
                text = mistype(chance, text)

            for _ in range(2 if chance.randrange(100) < 15 else 1):
                day = LAST_DAY - timedelta(
                    days=chance.randrange(RECENT_DAYS)
                )
                drafts.append(
                    Draft(
                        town=town,
                        person=person,
                        occurred_at=_moment(chance, day, range(8, 24)),
                        values={**_WRITTEN, "outcome": None},
                        phrase=phrase,
                        text=text,
                        split=split,
                    )
                )

    return drafts


def _moment(chance: Random, day: date, hours: range) -> datetime:
    return datetime.combine(
        day,
        time(
            chance.choice(hours),
            chance.randrange(60),
            chance.randrange(60),
        ),
    )
