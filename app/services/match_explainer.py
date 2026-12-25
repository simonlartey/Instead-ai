from datetime import datetime, timedelta
from typing import Any

from app.models.search_intent import SearchIntent
from app.models.stated_time import StatedTime
from app.schemas.search import SearchFilters
from app.schemas.search_intent import firm_needs
from app.services.need_checker import (
    METERS_PER_MILE,
    NeedStatus,
    check_firm_needs,
    check_soft_needs,
)
from app.services.opening_times import check_opening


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
        (
            status,
            _explain_firm_need(need, status, place, needs, intent),
        )
        for need, status in check_firm_needs(place, needs).items()
    ]

    if (
        intent.near_point is not None
        and needs.max_distance_meters is None
        and place.get("distance_miles") is not None
    ):
        reasons.append(
            (NeedStatus.MET, _describe_distance(place, intent))
        )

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
    intent: SearchIntent,
) -> str:
    is_met = status is NeedStatus.MET

    if need == "open_at" and needs.open_at is not None:
        return _explain_time(place, needs.open_at)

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
            f"{_describe_distance(place, intent)}, "
            f"{'within' if is_met else 'over'} "
            f"the {limit:.2f} mile limit"
        )

    return (
        f"Rated {place['rating']}, "
        f"{'at least' if is_met else 'below'} "
        f"the {needs.minimum_rating} you asked for"
    )


def _explain_time(place: dict[str, Any], wanted: StatedTime) -> str:
    """Name the hours around the time asked for, on the place's clock."""

    check = check_opening(place, wanted)

    if check.is_open is None:
        return f"Open {wanted.words}: not known"

    if check.span is None or check.now is None:
        return f"Not open {wanted.words}"

    opens, closes = check.span

    if closes - max(opens, check.now) >= timedelta(days=1):
        return "Open 24 hours"

    if opens <= check.now:
        return f"Open until {_write_time(closes)}"

    day = "" if opens.date() == check.now.date() else f"{opens:%A} "

    return (
        f"Open {day}from {_write_time(opens)} to {_write_time(closes)}"
    )


def _write_time(moment: datetime) -> str:
    return f"{moment:%I:%M %p}".lstrip("0")


def _describe_distance(
    place: dict[str, Any],
    intent: SearchIntent,
) -> str:
    miles = f"{place['distance_miles']:.2f} miles"

    if intent.near_point is None:
        return f"{miles} away"

    return f"{miles} from {intent.near_place}"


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
