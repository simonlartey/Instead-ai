from typing import Any

from app.models.search_intent import SearchIntent
from app.schemas.search import SearchFilters
from app.schemas.search_intent import firm_needs
from app.services.match_explainer import label_soft_need
from app.services.need_checker import (
    METERS_PER_MILE,
    NeedStatus,
    check_firm_needs,
    check_soft_needs,
)
from app.services.place_filter import PlaceFilterResult


NAMED_PLACES = 3


def write_answer(
    intent: SearchIntent,
    result: PlaceFilterResult,
    places: list[dict[str, Any]],
) -> str:
    """
    Describe the results in the order that they are shown.

    Written from the checked needs and not by the assistant, so the
    answer can never disagree with the places beside it.
    """

    if not places:
        return "I could not find any places matching your request."

    needs = firm_needs(intent)
    sentences = [_describe_fit(needs, result, places)]

    if intent.near_place:
        sentences.append(_describe_start(intent))

    named = places[:NAMED_PLACES]
    descriptions = [_describe_place(place) for place in named]
    sentences.append(
        f"{'The first is' if len(places) > 1 else 'It is'} "
        f"{', then '.join(descriptions)}."
    )

    if unconfirmed := _find_unconfirmed(named, intent):
        sentences.append(
            "Google's details do not confirm "
            f"{_join(unconfirmed, 'or')} for all of them."
            if len(named) > 1
            else "Google's details do not confirm "
            f"{_join(unconfirmed, 'or')}."
        )

    return " ".join(sentences)


def _describe_start(intent: SearchIntent) -> str:
    """Say where distances are measured from."""

    if intent.near_point is None:
        return (
            f"I could not find {intent.near_place} on the map, so "
            "distances are from your chosen location."
        )

    # The address shows whether the right place was found.
    address = intent.near_point.address

    return (
        f"Distances are from {intent.near_place}"
        f"{f' ({address})' if address else ''}."
    )


def _describe_fit(
    needs: SearchFilters,
    result: PlaceFilterResult,
    places: list[dict[str, Any]],
) -> str:
    if result.mode != "exact":
        return result.message

    checks = [check_firm_needs(place, needs) for place in places]

    if not checks[0]:
        return f"I found {_count(len(places))}."

    full_matches = sum(
        all(status is NeedStatus.MET for status in check.values())
        for check in checks
    )

    unclear = len(places) - full_matches
    more = f", and {unclear} more with details missing" if unclear else ""

    return (
        f"I found {_count(full_matches)} "
        f"{_join(_describe_needs(needs))}{more}."
    )


def _describe_needs(needs: SearchFilters) -> list[str]:
    descriptions = []

    if needs.open_now:
        descriptions.append("open now")

    if needs.open_at:
        descriptions.append(f"open {needs.open_at.words}")

    if needs.price_levels:
        descriptions.append("in your price range")

    if needs.max_distance_meters is not None:
        miles = needs.max_distance_meters / METERS_PER_MILE
        distance = f"{miles:.2f}".rstrip("0").rstrip(".")
        descriptions.append(
            f"within {distance} {'mile' if distance == '1' else 'miles'}"
        )

    if needs.minimum_rating is not None:
        descriptions.append(f"rated {needs.minimum_rating} or higher")

    return descriptions


def _describe_place(place: dict[str, Any]) -> str:
    details = []

    if place.get("distance_miles") is not None:
        details.append(f"{place['distance_miles']:.1f} miles away")

    if place.get("rating") is not None:
        details.append(f"rated {place['rating']}")

    name = place.get("name") or "an unnamed place"

    return f"{name} ({', '.join(details)})" if details else name


def _find_unconfirmed(
    places: list[dict[str, Any]],
    intent: SearchIntent,
) -> list[str]:
    """List the wishes that some place's details do not cover."""

    checks = [
        check_soft_needs(place, intent.soft_needs) for place in places
    ]
    unconfirmed = [
        label_soft_need(need)
        for need in intent.soft_needs
        if any(check[need] is NeedStatus.UNKNOWN for check in checks)
    ]

    return [*unconfirmed, *intent.preferences]


def _count(number: int) -> str:
    return "1 place" if number == 1 else f"{number} places"


def _join(items: list[str], last: str = "and") -> str:
    if len(items) < 2:
        return "".join(items)

    return f"{', '.join(items[:-1])} {last} {items[-1]}"
