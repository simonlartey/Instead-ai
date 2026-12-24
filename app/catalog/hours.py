"""Whether a location is open during a time window of a local day."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.catalog.facts import Answer, Fact, Reason, freshness_problem
from app.catalog.models import (
    Business,
    BusinessLocation,
    OpeningException,
    OpeningInterval,
)
from app.demand.choices import TimeWindow
from app.demand.models import Community
from app.extensions import db


# As in TIME_WINDOW_LABELS. The last one ends on the next day.
WINDOW_HOURS = {
    TimeWindow.MORNING: (time(6), time(12)),
    TimeWindow.AFTERNOON: (time(12), time(17)),
    TimeWindow.EVENING: (time(17), time(22)),
    TimeWindow.LATE_NIGHT: (time(22), time(6)),
}

# Closing at 10:05 PM is not being open late at night.
SHORTEST_VISIT = timedelta(hours=1)

_DAY = timedelta(days=1)

# Start and end, or None for a day that is closed.
Span = tuple[time, time] | None


@dataclass
class Hours:
    """The hours of one location. A day that is not here is not known."""

    zone: ZoneInfo
    confirmed_at: datetime | None
    week: dict[int, list[Span]] = field(
        default_factory=lambda: defaultdict(list)
    )
    exceptions: dict[date, list[Span]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def is_open(
        self, day: date, window: TimeWindow, now: datetime | None = None
    ) -> Fact:
        """
        Say whether people can go there in this window of this day.

        "Yes" needs an hour or more. The late night of a day runs until
        the next morning.
        """

        problem = freshness_problem(self.confirmed_at, now)

        if problem:
            return problem

        start, end = self._read(day, WINDOW_HOURS[window])
        open_time, is_complete = self._measure(day, start, end)

        if open_time >= end - start:
            return Fact(Answer.YES, Reason.OPEN_ALL)

        if open_time >= SHORTEST_VISIT:
            return Fact(Answer.YES, Reason.OPEN_PART)

        # A day without hours could still have been open.
        if not is_complete:
            return Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)

        return Fact(
            Answer.NO,
            Reason.OPEN_TOO_SHORT if open_time else Reason.CLOSED,
        )

    def _measure(
        self, day: date, start: datetime, end: datetime
    ) -> tuple[timedelta, bool]:
        """Return the open time in between, and if all hours are known."""

        spans = []
        is_complete = True

        # The night before can last until this day, and the late night
        # of this day until the next one.
        for other in (day - _DAY, day, day + _DAY):
            if self._read_moment(other, time()) >= end:
                continue

            hours = self._hours_of(other)

            if not hours:
                is_complete = False

            spans += [
                self._read(other, span) for span in hours if span is not None
            ]

        open_time = timedelta()
        counted_until = start

        for opens, closes in sorted(spans):
            opens = max(opens, counted_until)
            closes = min(closes, end)

            if closes > opens:
                open_time += closes - opens
                counted_until = closes

        return open_time, is_complete

    def _hours_of(self, day: date) -> list[Span]:
        """An exception replaces everything that starts on its day."""

        return self.exceptions.get(day) or self.week.get(day.weekday(), [])

    def _read(
        self, day: date, span: tuple[time, time]
    ) -> tuple[datetime, datetime]:
        opens, closes = span

        return (
            self._read_moment(day, opens),
            self._read_moment(day if closes > opens else day + _DAY, closes),
        )

    def _read_moment(self, day: date, local: time) -> datetime:
        """
        Turn a local time into a moment, so that lengths are real.

        A time that happens twice in the night of a clock change is the
        first one. A time that is skipped is moved an hour later.
        """

        return datetime.combine(day, local, self.zone).astimezone(
            timezone.utc
        )


def load_hours(location_ids: Iterable[int]) -> dict[int, Hours]:
    """Load the hours of many locations with three queries."""

    ids = set(location_ids)
    hours = {
        location_id: Hours(ZoneInfo(zone), confirmed_at)
        for location_id, confirmed_at, zone in db.session.execute(
            select(
                BusinessLocation.id,
                BusinessLocation.hours_confirmed_at,
                Community.time_zone,
            )
            .join(Business, Business.id == BusinessLocation.business_id)
            .join(Community, Community.id == Business.community_id)
            .where(BusinessLocation.id.in_(ids))
        )
    }

    for row in db.session.scalars(
        select(OpeningInterval).where(OpeningInterval.location_id.in_(ids))
    ):
        hours[row.location_id].week[row.weekday].append(_span_of(row))

    for row in db.session.scalars(
        select(OpeningException).where(OpeningException.location_id.in_(ids))
    ):
        hours[row.location_id].exceptions[row.day].append(_span_of(row))

    return hours


def _span_of(row: OpeningInterval | OpeningException) -> Span:
    if row.opens is None or row.closes is None:
        return None

    return row.opens, row.closes
