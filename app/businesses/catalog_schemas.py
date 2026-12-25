"""Turns what an owner sends into values that the catalog can hold.

Each field has to be there. A field that was forgotten must not become
"not known", because that would delete what the owner said before.
"""

from typing import Any
from uuid import UUID

from app.catalog.models import Availability
from app.demand.choices import Category, Need


LARGEST_PRICE = 10_000_000


class CatalogValidationError(ValueError):
    """Raised when something can't be saved. The text is for the owner."""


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
