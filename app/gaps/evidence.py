"""Collects what people asked for and answered in the last weeks."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.demand.choices import BUDGET_LABELS, Category, Need, TimeWindow
from app.demand.models import (
    Community,
    DemandEvent,
    EventType,
    NeedPhrase,
    Outcome,
)
from app.demand.totals import EVENT_VERSIONS
from app.extensions import db
from app.gaps.supply import WEEKDAYS, WEEKEND, Wish
from app.needs.models import NeedReading
from app.needs.reading import Asks, Days
from app.needs.saving import METHOD


# Four whole weeks, so that each weekday counts the same. Events are kept
# for less than 30 days.
PERIOD = timedelta(days=28)

# The late night belongs to the evening before.
_NIGHT_ENDS = timedelta(hours=6)


class WeekPart(StrEnum):
    WEEKDAYS = "weekdays"
    WEEKEND = "weekend"


WEEKDAYS_OF = {WeekPart.WEEKDAYS: WEEKDAYS, WeekPart.WEEKEND: WEEKEND}


class GroupedNeed(NamedTuple):
    """People who chose the same values want the same thing."""

    category: Category
    time_window: TimeWindow | None
    week_part: WeekPart
    max_price_cents: int | None
    needs: tuple[Need, ...]

    def to_wish(self) -> Wish:
        return Wish(
            self.category,
            WEEKDAYS_OF[self.week_part],
            self.time_window,
            self.max_price_cents,
            self.needs,
        )


@dataclass
class Evidence:
    """Different people, by what they did."""

    # Chose these values in a request.
    asked: set[str] = field(default_factory=set)
    # Wrote a sentence that was read like this. The reading can be wrong.
    wrote: set[str] = field(default_factory=set)
    # Looked for something like it. A search names no price, and no time
    # but the late night, so it can belong to more than one need.
    searched: set[str] = field(default_factory=set)
    # The last answer of each person after such a search.
    found: set[str] = field(default_factory=set)
    not_found: set[str] = field(default_factory=set)


class _Topic(NamedTuple):
    """What a search can say about a need."""

    category: Category
    is_late: bool
    week_part: WeekPart
    needs: tuple[Need, ...]


@dataclass
class _Answers:
    searched: set[str] = field(default_factory=set)
    # Later answers replace earlier ones.
    last: dict[str, str] = field(default_factory=dict)


def last_finished_day(community: Community, now: datetime) -> date:
    local = now.astimezone(ZoneInfo(community.time_zone))

    return local.date() - timedelta(days=1)


def collect_evidence(
    community: Community, last_day: date
) -> dict[GroupedNeed, Evidence]:
    """Group the events of the four weeks up to and with this day."""

    needs: dict[GroupedNeed, Evidence] = {}
    answers: dict[_Topic, _Answers] = {}
    zone = ZoneInfo(community.time_zone)

    for event in _load_events(community.id, last_day, zone):
        moment = event.occurred_at.astimezone(zone)

        if event.event_type == EventType.NEED_REQUESTED:
            need = (
                _read_written(event, moment)
                if event.is_written
                else _group(event, event.budget_cents, moment)
            )

            if need is not None:
                evidence = needs.setdefault(need, Evidence())
                people = evidence.wrote if event.is_written else evidence.asked
                people.add(event.person_code)

            continue

        topic = _topic_of(_group(event, None, moment))
        about = answers.setdefault(topic, _Answers())

        if event.event_type == EventType.SEARCH_COMPLETED:
            about.searched.add(event.person_code)
        else:
            about.last[event.person_code] = event.outcome

    for need, evidence in needs.items():
        about = answers.get(_topic_of(need), _Answers())
        evidence.searched |= about.searched

        for person, outcome in about.last.items():
            if outcome == Outcome.FOUND:
                evidence.found.add(person)
            else:
                evidence.not_found.add(person)

    return needs


def _load_events(
    community_id: int, last_day: date, zone: ZoneInfo
) -> Iterable[Any]:
    end = datetime.combine(last_day + timedelta(days=1), time(), zone)
    start = datetime.combine(
        last_day + timedelta(days=1) - PERIOD, time(), zone
    )

    return db.session.execute(
        select(
            DemandEvent.person_code,
            DemandEvent.event_type,
            DemandEvent.outcome,
            DemandEvent.occurred_at,
            DemandEvent.category,
            DemandEvent.time_window,
            DemandEvent.budget_cents,
            DemandEvent.needs,
            NeedPhrase.event_id.is_not(None).label("is_written"),
            NeedReading.asks,
            NeedReading.category.label("read_category"),
            NeedReading.time_window.label("read_time_window"),
            NeedReading.max_price_cents.label("read_price"),
            NeedReading.days.label("read_days"),
            NeedReading.needs.label("read_needs"),
        )
        .outerjoin(NeedPhrase, NeedPhrase.event_id == DemandEvent.id)
        .outerjoin(
            NeedReading,
            (NeedReading.event_id == DemandEvent.id)
            & (NeedReading.method == METHOD),
        )
        .where(
            DemandEvent.community_id == community_id,
            DemandEvent.schema_version.in_(EVENT_VERSIONS),
            DemandEvent.occurred_at >= start,
            DemandEvent.occurred_at < end,
        )
        .order_by(DemandEvent.occurred_at, DemandEvent.id)
    )


def _group(event: Any, price: int | None, moment: datetime) -> GroupedNeed:
    """
    Read the values that someone chose.

    Nobody can choose the days yet, so they are the days on which people
    ask. That is a guess.
    """

    return GroupedNeed(
        Category(event.category),
        _window(event.time_window),
        _week_part(moment, event.time_window),
        price,
        _sorted(event.needs),
    )


def _read_written(event: Any, moment: datetime) -> GroupedNeed | None:
    """Use what was read from the sentence, if it asks for something."""

    if event.asks != Asks.SOMETHING:
        return None

    price = event.read_price

    if price is not None:
        # The choice that includes this price.
        price = min(
            (cents for cents in BUDGET_LABELS if cents >= price), default=None
        )

        if price is None:
            return None

    return GroupedNeed(
        Category(event.read_category),
        _window(event.read_time_window),
        (
            WeekPart.WEEKEND
            if event.read_days == Days.WEEKEND
            else _week_part(moment, event.read_time_window)
        ),
        price,
        _sorted(event.read_needs),
    )


def _topic_of(need: GroupedNeed) -> _Topic:
    return _Topic(
        need.category,
        need.time_window == TimeWindow.LATE_NIGHT,
        need.week_part,
        need.needs,
    )


def _week_part(moment: datetime, window: str | None) -> WeekPart:
    if window == TimeWindow.LATE_NIGHT:
        moment -= _NIGHT_ENDS

    return (
        WeekPart.WEEKEND if moment.weekday() in WEEKEND else WeekPart.WEEKDAYS
    )


def _window(value: str | None) -> TimeWindow | None:
    return None if value is None else TimeWindow(value)


def _sorted(needs: Iterable[str]) -> tuple[Need, ...]:
    return tuple(sorted(Need(need) for need in needs))
