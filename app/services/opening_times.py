"""Checks opening hours at a time that someone asks about."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from app.models.stated_time import DAY_MINUTES, StatedTime


DAYS_COVERED = 7
WEEK_MINUTES = 7 * DAY_MINUTES
MINUTE = timedelta(minutes=1)

Span = tuple[datetime, datetime]


@dataclass(frozen=True)
class OpeningHours:
    """
    The hours of one place, on its own clock.

    The dated ones include holidays, but only for seven days from the
    day of the search. The weekly ones are in minutes after Sunday, 00:00.
    """

    utc_offset_minutes: int
    dated: tuple[Span, ...] | None = None
    weekly: tuple[tuple[int, int], ...] | None = None

    def find_spans(
        self, start: datetime, end: datetime, now: datetime
    ) -> list[Span] | None:
        """Return the spans around a time, or None if not known."""

        today = _start_of_day(now)

        if (
            self.dated is not None
            and today <= start
            and end <= today + timedelta(days=DAYS_COVERED)
        ):
            return _join(self.dated)

        if self.weekly is None:
            return None

        # Date by date, so a clock change does not move the hours.
        sunday = _start_of_day(start) - timedelta(
            days=(start.weekday() + 1) % 7
        )

        return _join(
            (
                sunday + timedelta(days=7 * week, minutes=opens),
                sunday + timedelta(days=7 * week, minutes=closes),
            )
            for week in (-1, 0, 1)
            for opens, closes in self.weekly
        )


@dataclass(frozen=True)
class OpeningCheck:
    """
    Say if a place is open at a time, and from when to when.

    Not known is None. All times are on the place's clock.
    """

    is_open: bool | None
    span: Span | None = None
    now: datetime | None = None


def read_opening_hours(place: dict[str, Any]) -> OpeningHours | None:
    """Read the hours of a place from Google."""

    offset = place.get("utcOffsetMinutes")

    if isinstance(offset, bool) or not isinstance(offset, int):
        return None

    dated = _read_dated(place.get("currentOpeningHours"))
    weekly = _read_weekly(place.get("regularOpeningHours"))

    if dated is None and weekly is None:
        return None

    return OpeningHours(offset, dated, weekly)


def check_opening(place: dict[str, Any], wanted: StatedTime) -> OpeningCheck:
    now = wanted.checked_at or datetime.now(timezone.utc)
    hours = place.get("opening_hours")

    if not isinstance(hours, OpeningHours):
        return OpeningCheck(None)

    local_now = _on_clock(now, hours.utc_offset_minutes)
    asked = _on_clock(wanted.asked_at or now, hours.utc_offset_minutes)
    start, end = wanted.find_window(asked, local_now)
    spans = hours.find_spans(start, end, local_now)

    if spans is None:
        return OpeningCheck(None)

    for opens, closes in spans:
        fits = (
            opens <= start and end <= closes
            if wanted.is_all
            else max(opens, start) < min(closes, end)
        )

        if fits:
            return OpeningCheck(True, (opens, closes), local_now)

    return OpeningCheck(False)


def _start_of_day(moment: datetime) -> datetime:
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def _on_clock(moment: datetime, offset: int) -> datetime:
    """Return what the clock shows, without seconds."""

    local = moment.astimezone(timezone.utc) + timedelta(minutes=offset)

    return local.replace(second=0, microsecond=0, tzinfo=None)


def _join(spans: Iterable[Span]) -> list[Span]:
    """Join spans that follow each other, such as days without a break."""

    joined: list[Span] = []

    for opens, closes in sorted(spans):
        if joined and opens <= joined[-1][1] + MINUTE:
            joined[-1] = (joined[-1][0], max(joined[-1][1], closes))
        else:
            joined.append((opens, closes))

    return joined


def _read_dated(hours: Any) -> tuple[Span, ...] | None:
    if not isinstance(hours, dict):
        return None

    periods = hours.get("periods")

    if not periods:
        # Google leaves out the periods of a week without any.
        lines = hours.get("weekdayDescriptions")
        is_closed = (
            isinstance(lines, list)
            and len(lines) == DAYS_COVERED
            and all(str(line).endswith("Closed") for line in lines)
        )

        return () if is_closed else None

    try:
        return tuple(
            (_read_date(period["open"]), _read_date(period["close"]))
            for period in periods
        )
    except (KeyError, TypeError, ValueError):
        return None


def _read_date(point: dict[str, Any]) -> datetime:
    day = point["date"]
    moment = datetime.combine(
        date(day["year"], day["month"], day["day"]),
        time(point.get("hour", 0), point.get("minute", 0)),
    )

    # Hours that go on after the last day are cut off at 23:59.
    if point.get("truncated") and moment.minute == 59:
        moment += MINUTE

    return moment


def _read_weekly(hours: Any) -> tuple[tuple[int, int], ...] | None:
    if not isinstance(hours, dict) or not hours.get("periods"):
        return None

    spans = []

    try:
        for period in hours["periods"]:
            opens = _read_minutes(period["open"])

            # Only a place that never closes has no closing time.
            if period.get("close") is None:
                return ((0, WEEK_MINUTES),)

            closes = _read_minutes(period["close"])
            spans.append(
                (opens, closes + (WEEK_MINUTES if closes <= opens else 0))
            )
    except (KeyError, TypeError):
        return None

    return tuple(spans)


def _read_minutes(point: dict[str, Any]) -> int:
    return (
        point.get("day", 0) * DAY_MINUTES
        + point.get("hour", 0) * 60
        + point.get("minute", 0)
    )
