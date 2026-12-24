from typing import Any

from evaluation.town import Place


def meets(place: Place, need: dict[str, Any], asked_at: str) -> bool:
    """
    Return whether a place meets one need.

    A fact such as "quiet" counts only when a student tip supports it.
    """

    [(kind, value)] = need.items()

    if kind == "type":
        return place.type in value

    if kind == "fact":
        return value in place.facts

    if kind == "any_fact":
        return bool(place.facts.intersection(value))

    if kind == "open_at":
        return place.is_open(
            asked_at if value == "asked" else value
        )

    if kind == "max_miles":
        return place.miles <= value

    if kind == "max_price":
        return place.price is not None and place.price <= value

    if kind == "min_price":
        return place.price is not None and place.price >= value

    if kind == "min_rating":
        return place.rating >= value

    raise ValueError(f"Unknown need: {kind}")


def grade(
    place: Place,
    firm_needs: list[dict[str, Any]],
    soft_needs: list[dict[str, Any]],
    asked_at: str,
) -> int:
    """Grade 2 meets every need, 1 every firm need, 0 anything else."""

    if not all(meets(place, need, asked_at) for need in firm_needs):
        return 0

    if all(meets(place, need, asked_at) for need in soft_needs):
        return 2

    return 1
