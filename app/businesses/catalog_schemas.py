"""Turns what an owner sends into values that the catalog can hold.

Each field has to be there. A field that was forgotten must not become
"not known", because that would delete what the owner said before.
"""

import re
from datetime import date, time, timedelta
from typing import Any, NamedTuple, TypeAlias
from uuid import UUID

from app.catalog.models import Availability
from app.demand.choices import Category, Need


LARGEST_PRICE = 10_000_000
MAX_SPANS = 4
MAX_DAYS = 60
LAST_DAY = timedelta(days=400)

_TIME = re.compile(r"([01][0-9]|2[0-3]):[0-5][0-9]", re.ASCII)
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)

# Opens and closes. An empty list means closed all day.
Spans: TypeAlias = list[tuple[time, time]]


class CatalogValidationError(ValueError):
    """Raised when something can't be saved. The text is for the owner."""


class NewHours(NamedTuple):
    # From Monday. None means not known.
    week: list[Spans | None]
    days: dict[date, Spans]


def parse_id(data: Any, name: str) -> int:
    value = _object(data).get(name)

    # True counts as 1 in Python.
    if type(value) is not int or not 0 < value < 2**31:
        raise CatalogValidationError(f"{name} must be a positive number.")

    return value


def parse_request_id(data: Any) -> UUID:
    try:
        return UUID(_object(data)["request_id"])
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise CatalogValidationError("request_id must be a UUID.") from error


def parse_offer(data: Any) -> dict[str, Any]:
    data = _object(data)
    price = _read(data, "price_cents")

    if price is not None and (
        type(price) is not int or not 0 <= price <= LARGEST_PRICE
    ):
        raise CatalogValidationError(
            "The price must be between $0 and $100,000, or empty."
        )

    met = _parse_needs(data, "needs_met")
    not_met = _parse_needs(data, "needs_not_met")

    if not set(met).isdisjoint(not_met):
        raise CatalogValidationError(
            "An offer can't both have and not have the same thing."
        )

    return {
        "category": _parse_choice(data, "category", set(Category)),
        "price_cents": price,
        "needs_met": met,
        "needs_not_met": not_met,
        "availability": _parse_choice(
            data, "availability", set(Availability)
        ),
    }


def parse_hours(data: Any, today: date) -> NewHours:
    data = _object(data)
    week = _read(data, "week")
    days = _read(data, "days")

    if not isinstance(week, list) or len(week) != 7:
        raise CatalogValidationError("The week must have seven days.")

    if not isinstance(days, list) or len(days) > MAX_DAYS:
        raise CatalogValidationError(
            f"There can be up to {MAX_DAYS} special days."
        )

    special: dict[date, Spans] = {}

    for item in days:
        day = _parse_day(_object(item).get("day"), today)

        if day in special:
            raise CatalogValidationError("A special day is there twice.")

        special[day] = _parse_spans(_object(item).get("hours"))

    return NewHours(
        [None if spans is None else _parse_spans(spans) for spans in week],
        special,
    )


def _object(data: Any) -> dict[str, Any]:
    return data if isinstance(data, dict) else {}


def _read(data: dict[str, Any], name: str) -> Any:
    if name not in data:
        raise CatalogValidationError(f"{name} is missing.")

    return data[name]


def _parse_choice(data: dict[str, Any], name: str, choices: set[Any]) -> str:
    value = _read(data, name)

    if not isinstance(value, str) or value not in choices:
        raise CatalogValidationError(f"Choose {name} from the list.")

    return value


def _parse_needs(data: dict[str, Any], name: str) -> list[str]:
    values = _read(data, name)

    if not isinstance(values, list) or not all(
        isinstance(value, str) and value in set(Need) for value in values
    ):
        raise CatalogValidationError(f"Choose {name} from the list.")

    return sorted(set(values))


def _parse_day(value: Any, today: date) -> date:
    try:
        if not isinstance(value, str) or not _DAY.fullmatch(value):
            raise ValueError

        day = date.fromisoformat(value)
    except ValueError as error:
        raise CatalogValidationError(
            "A special day must be a date such as 2027-01-31."
        ) from error

    if not today <= day <= today + LAST_DAY:
        raise CatalogValidationError(
            "A special day must be between today and "
            f"{LAST_DAY.days} days from now."
        )

    return day


def _parse_spans(values: Any) -> Spans:
    if not isinstance(values, list) or len(values) > MAX_SPANS:
        raise CatalogValidationError(
            f"A day can have up to {MAX_SPANS} opening times."
        )

    spans = sorted(
        (
            _parse_time(_object(value).get("opens")),
            _parse_time(_object(value).get("closes")),
        )
        for value in values
    )

    for (opens, closes), (next_opens, _) in zip(
        spans, spans[1:], strict=False
    ):
        # An end that is not after the start is on the next day.
        if closes <= opens or closes > next_opens:
            raise CatalogValidationError(
                "Two opening times of a day overlap."
            )

    return spans


def _parse_time(value: Any) -> time:
    if not isinstance(value, str) or not _TIME.fullmatch(value):
        raise CatalogValidationError("A time must look like 09:30.")

    return time.fromisoformat(value)
