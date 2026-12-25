"""Turns what an owner sends into the values of an offer."""

from typing import Any
from uuid import UUID

from app.offers.models import LARGEST_CAPACITY, LONGEST_RUN


LARGEST_PRICE = 10_000_000
LONGEST_TITLE = 80
LONGEST_DETAILS = 600
LONGEST_NOTE = 300
_LARGEST_ID = 2**31 - 1


class OfferValidationError(ValueError):
    """Raised when something can't be saved. The text is for the owner."""


def parse_facts(data: Any, smallest_goal: int) -> dict[str, Any]:
    """Each field has to be there, so that nothing is lost by mistake."""

    return {
        "location_id": read_number(data, "location_id", 1, _LARGEST_ID),
        "title": read_text(data, "title", LONGEST_TITLE),
        "details": read_text(data, "details", LONGEST_DETAILS),
        "price_cents": _read_optional(data, "price_cents", 0, LARGEST_PRICE),
        "capacity": read_number(data, "capacity", 1, LARGEST_CAPACITY),
        "interest_goal": _read_optional(
            data, "interest_goal", smallest_goal, LARGEST_CAPACITY
        ),
        "runs_days": read_number(data, "runs_days", 1, LONGEST_RUN),
    }


def read_version(data: Any) -> int:
    return read_number(data, "version", 1, _LARGEST_ID)


def read_id(data: Any, name: str) -> UUID:
    try:
        return UUID(_read(data, name))
    except (AttributeError, TypeError, ValueError) as error:
        raise OfferValidationError(f"{name} must be a UUID.") from error


def read_text(data: Any, name: str, longest: int) -> str:
    value = _read(data, name)
    text = value.strip() if isinstance(value, str) else ""

    # PostgreSQL can't save this one.
    if not 0 < len(text) <= longest or "\x00" in text:
        raise OfferValidationError(
            f"{name} must have 1 to {longest} letters."
        )

    return text


def read_number(data: Any, name: str, smallest: int, largest: int) -> int:
    value = _read(data, name)

    # True counts as 1 in Python.
    if type(value) is not int or not smallest <= value <= largest:
        raise OfferValidationError(
            f"{name} must be from {smallest} to {largest}."
        )

    return value


def _read_optional(
    data: Any, name: str, smallest: int, largest: int
) -> int | None:
    if _read(data, name) is None:
        return None

    return read_number(data, name, smallest, largest)


def _read(data: Any, name: str) -> Any:
    if not isinstance(data, dict) or name not in data:
        raise OfferValidationError(f"{name} is missing.")

    return data[name]
