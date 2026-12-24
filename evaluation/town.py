import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.providers.places.google_provider import GooglePlacesProvider


DATA = Path(__file__).parent / "data"
SEALED = DATA / "sealed.json"
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DAY_MINUTES = 24 * 60
MONDAY = datetime(2027, 3, 1, tzinfo=timezone.utc)

# Where every question is asked. The point is in the open ocean.
CAMPUS = (40.0, -40.0)


def parse_time(value: str) -> tuple[int, int]:
    """Turn a time such as "thu 19:30" into a day and minutes."""

    day, clock = value.split()

    return DAYS.index(day), _minutes(clock)


def _minutes(clock: str) -> int:
    hours, minutes = clock.split(":")

    return int(hours) * 60 + int(minutes)


def find_date(time: str) -> datetime:
    """Turn a time such as "thu 19:30" into one in an ordinary week."""

    day, minutes = parse_time(time)

    return MONDAY + timedelta(days=day, minutes=minutes)


def _point(day: date, clock: str) -> dict[str, Any]:
    days, minutes = divmod(_minutes(clock), DAY_MINUTES)
    day += timedelta(days=days)

    return {
        "date": {"year": day.year, "month": day.month, "day": day.day},
        "hour": minutes // 60,
        "minute": minutes % 60,
    }


@dataclass(frozen=True)
class Place:
    """An invented place, with what student tips say about it."""

    id: str
    name: str
    type: str
    type_label: str
    latitude: float
    longitude: float
    price: int | None
    rating: float
    reviews: int
    hours: tuple
    facts: frozenset[str]

    @classmethod
    def from_dict(cls, data: dict[str, Any], facts: Iterable[str]) -> "Place":
        return cls(
            **{**data, "hours": tuple(data["hours"])},
            facts=frozenset(facts),
        )

    @property
    def miles(self) -> float:
        miles = GooglePlacesProvider._calculate_distance_miles(
            *CAMPUS,
            self.latitude,
            self.longitude,
        )
        assert miles is not None

        return miles

    def periods(self, first_day: date) -> list[dict[str, Any]]:
        """Return a week of hours the way that Google writes them."""

        periods = []

        for number in range(7):
            day = first_day + timedelta(days=number)
            hours = self.hours[day.weekday()]

            if hours:
                periods.append(
                    {
                        "open": _point(day, hours[0]),
                        "close": _point(day, hours[1]),
                    }
                )

        return periods

    def is_open(self, time: str) -> bool:
        """Closing times after midnight are written as 25:00 and up."""

        day, minute = parse_time(time)
        today = self.hours[day]
        yesterday = self.hours[day - 1]

        return bool(
            today
            and _minutes(today[0]) <= minute < _minutes(today[1])
        ) or bool(
            yesterday
            and minute + DAY_MINUTES < _minutes(yesterday[1])
        )


@dataclass(frozen=True)
class Question:
    id: str
    held_out: bool
    text: str
    asked_at: str
    intent: dict[str, Any]
    firm_needs: list[dict[str, Any]]
    soft_needs: list[dict[str, Any]]
    grades: dict[str, int]


def _load(name: str) -> list[dict[str, Any]]:
    data = json.loads((DATA / f"{name}.json").read_text("utf-8"))

    return data[name]


def load_tips() -> list[dict[str, Any]]:
    return _load("tips")


def load_places() -> list[Place]:
    facts: dict[str, set[str]] = {}

    for tip in load_tips():
        facts.setdefault(tip["place_id"], set()).update(
            tip["supports"]
        )

    return [
        Place.from_dict(place, facts.get(place["id"], ()))
        for place in _load("places")
    ]


def load_questions() -> list[Question]:
    return [Question(**question) for question in _load("questions")]


def load_sealed() -> list[Question]:
    data = json.loads(SEALED.read_text("utf-8"))

    return [Question(**question) for question in data["questions"]]


def note_opening(reason: str, day: str) -> int:
    """Write down that the sealed questions are used, and how often."""

    text = SEALED.read_text("utf-8")
    opened = json.loads(text)["opened"]
    before = f'"opened": {json.dumps(opened)}'
    opened.append({"day": day, "reason": reason})
    SEALED.write_text(
        text.replace(before, f'"opened": {json.dumps(opened)}', 1), "utf-8"
    )

    return len(opened)
