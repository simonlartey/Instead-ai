from enum import Enum
from typing import Any

from app.schemas.search import SearchFilters


METERS_PER_MILE = 1609.344


class NeedStatus(Enum):
    """Say whether a place's details show that it meets a need."""

    MET = "met"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"


def check_firm_needs(
    place: dict[str, Any],
    needs: SearchFilters,
) -> dict[str, NeedStatus]:
    """Check each firm need that was asked for."""

    checks = {}

    if needs.open_now is not None:
        checks["open_now"] = _check(
            _boolean(place.get("open_now")),
            lambda is_open: is_open is needs.open_now,
        )

    if needs.price_levels:
        checks["price"] = _check(
            _number(place.get("price_level")),
            lambda level: level in needs.price_levels,
        )

    if needs.max_distance_meters is not None:
        checks["distance"] = _check(
            _number(place.get("distance_miles")),
            lambda miles: (
                miles * METERS_PER_MILE
                <= needs.max_distance_meters
            ),
        )

    if needs.minimum_rating is not None:
        checks["rating"] = _check(
            _number(place.get("rating")),
            lambda rating: rating >= needs.minimum_rating,
        )

    return checks


def _check(value, meets_need) -> NeedStatus:
    if value is None:
        return NeedStatus.UNKNOWN

    return NeedStatus.MET if meets_need(value) else NeedStatus.NOT_MET


def _boolean(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(
        value,
        (int, float),
    ):
        return None

    return value
