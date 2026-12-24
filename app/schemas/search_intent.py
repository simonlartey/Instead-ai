from collections.abc import Callable
from typing import Any

from app.models.search_intent import SearchIntent
from app.models.soft_needs import find_soft_need
from app.schemas.search import SearchFilters, SearchValidationError


PRICE_LEVELS = {
    "PRICE_LEVEL_FREE",
    "PRICE_LEVEL_INEXPENSIVE",
    "PRICE_LEVEL_MODERATE",
    "PRICE_LEVEL_EXPENSIVE",
    "PRICE_LEVEL_VERY_EXPENSIVE",
}
MAX_TEXT_LENGTH = 100
MAX_QUERY_LENGTH = 500
MAX_PREFERENCES = 10


def build_search_intent(query: str, payload: Any) -> SearchIntent:
    """
    Check the assistant's reading of a request, field by field.

    A field with a bad value is left out, so that one mistake does not
    lose the rest. With no usable fields, the user's own words are
    searched.
    """

    if not isinstance(payload, dict):
        raise ValueError("Search intent must be a JSON object")

    soft_needs, preferences = _parse_preferences(
        payload.get("preferences")
    )

    return SearchIntent(
        original_query=query,
        search_query=(
            _parse_text(
                payload.get("search_query"),
                MAX_QUERY_LENGTH,
            )
            or query.strip()
        ),
        category=_parse_text(payload.get("category")),
        cuisine=_parse_text(payload.get("cuisine")),
        price_levels=_parse_price_levels(
            payload.get("price_levels")
        ),
        preferences=preferences,
        soft_needs=soft_needs,
        max_distance_meters=_valid_or_none(
            SearchFilters._parse_max_distance_meters,
            payload.get("max_distance_meters"),
        ),
        # False means that opening hours do not matter, not that the
        # place should be closed.
        open_now=payload.get("open_now") is True or None,
    )


def _parse_text(
    value: Any,
    max_length: int = MAX_TEXT_LENGTH,
) -> str | None:
    if not isinstance(value, str):
        return None

    text = value.strip()

    return text if 0 < len(text) <= max_length else None


def _parse_price_levels(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()

    levels = [
        level
        for level in value
        if isinstance(level, str) and level in PRICE_LEVELS
    ]

    return tuple(dict.fromkeys(levels))


def _parse_preferences(
    value: Any,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Split preferences into known soft needs and plain text."""

    if not isinstance(value, list):
        return (), ()

    needs = {}
    plain = {}

    for item in value[:MAX_PREFERENCES]:
        text = _parse_text(item)

        if text is None:
            continue

        need = find_soft_need(text)

        if need is None:
            plain[text] = None
        else:
            needs[need] = None

    return tuple(needs), tuple(plain)


def _valid_or_none(parse: Callable[[Any], Any], value: Any) -> Any:
    try:
        return parse(value)
    except SearchValidationError:
        return None
