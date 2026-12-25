import re
from enum import Enum
from typing import Any

from app.schemas.search import SearchFilters
from app.services.opening_times import check_opening


METERS_PER_MILE = 1609.344

# Google place types that show that a soft need is met. Other needs,
# such as quiet, cannot be seen in a place's details.
SOFT_NEED_TYPES = {
    "vegan": {"vegan_restaurant"},
    "vegetarian": {"vegetarian_restaurant", "vegan_restaurant"},
    "halal": {"halal_restaurant"},
    "live_music": {"live_music_venue"},
    "outdoor": {
        "beach",
        "botanical_garden",
        "city_park",
        "garden",
        "hiking_area",
        "national_park",
        "nature_preserve",
        "park",
        "picnic_ground",
        "scenic_spot",
        "state_park",
    },
}
# Google leaves out the first AM or PM when both are the same.
LAST_OPENING = re.compile(
    r"(\d{1,2}):(\d{2})\s*([AP]M)?\s*[–-]\s*"
    r"(\d{1,2}):(\d{2})\s*([AP]M)\s*$"
)
LATE_MINUTES = 23 * 60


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

    if needs.open_at is not None:
        checks["open_at"] = _check(
            check_opening(place, needs.open_at).is_open,
            lambda is_open: is_open,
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


def check_soft_needs(
    place: dict[str, Any],
    needs: tuple[str, ...],
) -> dict[str, NeedStatus]:
    """Check soft needs against the type and hours of a place."""

    return {
        need: (
            _closes_late(place.get("hours_text"))
            if need == "late_night"
            else _has_type(place, SOFT_NEED_TYPES.get(need, set()))
        )
        for need in needs
    }


def _has_type(
    place: dict[str, Any],
    types: set[str],
) -> NeedStatus:
    place_types = place.get("types")

    if not isinstance(place_types, list):
        place_types = []

    if types.intersection([place.get("primary_type"), *place_types]):
        return NeedStatus.MET

    return NeedStatus.UNKNOWN


def _closes_late(hours_text: Any) -> NeedStatus:
    """Read today's hours, such as "Friday: 8:00 AM – 11:00 PM"."""

    if not isinstance(hours_text, str):
        return NeedStatus.UNKNOWN

    if hours_text.endswith("Open 24 hours"):
        return NeedStatus.MET

    if hours_text.endswith("Closed"):
        return NeedStatus.NOT_MET

    match = LAST_OPENING.search(hours_text)

    if match is None:
        return NeedStatus.UNKNOWN

    opens = _minutes(match[1], match[2], match[3] or match[6])
    closes = _minutes(match[4], match[5], match[6])

    # Closing before it opens means closing after midnight.
    if closes <= opens or closes >= LATE_MINUTES:
        return NeedStatus.MET

    return NeedStatus.NOT_MET


def _minutes(hour: str, minute: str, half: str) -> int:
    return (
        int(hour) % 12 * 60
        + int(minute)
        + (12 * 60 if half == "PM" else 0)
    )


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
