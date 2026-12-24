from typing import Any

from app.models.search_intent import SearchIntent
from app.schemas.search import SearchFilters
from app.schemas.search_intent import firm_needs
from app.services.need_checker import (
    METERS_PER_MILE,
    NeedStatus,
    check_firm_needs,
    check_soft_needs,
)


SOFT_NEED_LABELS = {"wifi": "Wi-Fi", "late_night": "Open late"}
STATUS_ORDER = tuple(NeedStatus)


def explain_match(
    place: dict[str, Any],
    intent: SearchIntent,
) -> list[dict[str, str]]:
    """
    Say how a place compares with each need in a request.

    Every reason comes from the place's own details. A need that they
    do not cover is reported as not confirmed.
    """

    needs = firm_needs(intent)
    reasons = [
        (status, _explain_firm_need(need, status, place, needs))
        for need, status in check_firm_needs(place, needs).items()
    ]
    reasons += [
        (status, _explain_soft_need(need, status, place))
        for need, status in check_soft_needs(
            place,
            intent.soft_needs,
        ).items()
    ]
    reasons += [
        (
            NeedStatus.UNKNOWN,
            f"{_capitalize(preference)}: not confirmed",
        )
        for preference in intent.preferences
    ]
    reasons.sort(key=lambda reason: STATUS_ORDER.index(reason[0]))

    return [
        {"status": status.value, "text": text}
        for status, text in reasons
    ]


def _explain_firm_need(
    need: str,
    status: NeedStatus,
    place: dict[str, Any],
    needs: SearchFilters,
) -> str:
    is_met = status is NeedStatus.MET

    if status is NeedStatus.UNKNOWN:
        return {
            "open_now": "Opening hours: not confirmed",
            "price": "Price: not confirmed",
            "distance": "Distance: not confirmed",
            "rating": "Rating: not confirmed",
        }[need]

    if need == "open_now":
        return "Open now" if place["open_now"] else "Closed now"

    if need == "price":
        return (
            f"Price {'$' * int(place['price_level'])}, "
            f"{'in' if is_met else 'outside'} your price range"
        )

    if need == "distance":
        limit = needs.max_distance_meters / METERS_PER_MILE

        return (
            f"{place['distance_miles']:.2f} miles away, "
            f"{'within' if is_met else 'over'} "
            f"your limit of {limit:.2f}"
        )

    return (
        f"Rated {place['rating']}, "
        f"{'at least' if is_met else 'below'} "
        f"the {needs.minimum_rating} you asked for"
    )


def label_soft_need(need: str) -> str:
    """Return a soft need as words to show."""

    return SOFT_NEED_LABELS.get(
        need,
        _capitalize(need.replace("_", " ")),
    )


def _explain_soft_need(
    need: str,
    status: NeedStatus,
    place: dict[str, Any],
) -> str:
    label = label_soft_need(need)

    if status is NeedStatus.UNKNOWN:
        return f"{label}: not confirmed"

    if need == "late_night":
        answer = "yes" if status is NeedStatus.MET else "no"

        return f"{label}: {answer} ({place['hours_text']})"

    return f"{label}: shown by its Google place type"


def _capitalize(text: str) -> str:
    return text[:1].upper() + text[1:]
