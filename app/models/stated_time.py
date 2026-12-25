from dataclasses import dataclass
from datetime import datetime, timedelta


TOMORROW = "tomorrow"
DAY_MINUTES = 24 * 60
NIGHT_STARTS = 22 * 60


@dataclass(frozen=True)
class StatedTime:
    """
    When a place should be open, such as "past midnight".

    The minutes count from the start of a day on the place's own clock.
    They can be below zero or above a day.
    """

    # Said after "open", as in "open past midnight".
    words: str
    start: int
    end: int
    # A weekday counts from Monday, 0. Without a day it is the next
    # time that the clock shows this.
    day: str | int | None = None
    # Open the whole time, and not only some of it.
    is_all: bool = False
    # "Open 24 hours" counts from now.
    from_now: bool = False
    # Both in UTC. A follow-up keeps the first and renews the second.
    asked_at: datetime | None = None
    checked_at: datetime | None = None

    @property
    def is_late(self) -> bool:
        return (
            self.start < 0
            or self.start >= NIGHT_STARTS
            or self.end <= 5 * 60
        )

    def find_window(
        self, asked: datetime, now: datetime
    ) -> tuple[datetime, datetime]:
        """Return the start and end, for times on the place's clock."""

        if self.from_now:
            return now, now + timedelta(minutes=self.end)

        start, end = self._next_window(asked)

        # The time that the conversation was about has passed.
        if end <= now:
            start, end = self._next_window(now)

        return start if self.is_all else max(start, now), end

    def _next_window(self, asked: datetime) -> tuple[datetime, datetime]:
        first = asked.replace(hour=0, minute=0, second=0, microsecond=0)

        if self.day == TOMORROW:
            first += timedelta(days=1)
        elif isinstance(self.day, int):
            first += timedelta(days=(self.day - first.weekday()) % 7)

        if first + timedelta(minutes=self.end) <= asked:
            first += timedelta(days=1 if self.day is None else 7)

        return (
            first + timedelta(minutes=self.start),
            first + timedelta(minutes=self.end),
        )
