import re
from typing import Any


MAX_SAVED_PLACES = 100
MAX_DETAILS_PER_REQUEST = 25

# The ID becomes part of a Google URL, so only these are allowed.
PLACE_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,255}")


class SavedPlaceValidationError(ValueError):
    """Raised when saved place data is invalid."""


def parse_saved_place_ids(
    data: Any,
    *,
    max_count: int = MAX_SAVED_PLACES,
) -> list[str]:
    """Return the validated place IDs of a request, without repeats."""

    place_ids = (
        data.get("place_ids") if isinstance(data, dict) else None
    )

    if (
        not isinstance(place_ids, list)
        or not 1 <= len(place_ids) <= max_count
    ):
        raise SavedPlaceValidationError(
            f"Send between 1 and {max_count} place IDs."
        )

    if not all(
        isinstance(place_id, str)
        and PLACE_ID_PATTERN.fullmatch(place_id)
        for place_id in place_ids
    ):
        raise SavedPlaceValidationError("A place ID is not valid.")

    return list(dict.fromkeys(place_ids))
