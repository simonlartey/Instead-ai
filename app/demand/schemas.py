from collections.abc import Iterable
from typing import Any

from app.demand.choices import BUDGET_LABELS, Category, Need, TimeWindow


class DemandValidationError(ValueError):
    """Raised when a request holds something else than fixed values."""


def _object(data: Any) -> dict:
    return data if isinstance(data, dict) else {}


def parse_community_id(data: Any) -> int:
    value = _object(data).get("community_id")

    # True counts as 1 in Python.
    if type(value) is not int or not 0 < value < 2**31:
        raise DemandValidationError("Choose an area.")

    return value


def parse_wish(data: Any) -> dict:
    """Return the validated choices of a request."""

    data = _object(data)
    budget = data.get("budget_cents")
    needs = data.get("needs", [])

    if budget is not None and (
        type(budget) is not int or budget not in BUDGET_LABELS
    ):
        raise DemandValidationError("Choose a budget from the list.")

    if not isinstance(needs, list) or not all(
        isinstance(need, str) and need in set(Need) for need in needs
    ):
        raise DemandValidationError("Choose needs from the list.")

    return {
        "category": _choice(data.get("category"), Category, "a category"),
        "budget_cents": budget,
        "time_window": (
            None
            if data.get("time_window") is None
            else _choice(data["time_window"], TimeWindow, "a time")
        ),
        # Sorted, so the same choices are always the same request.
        "needs": sorted(set(needs)),
    }


def _choice(value: Any, choices: Iterable[str], name: str) -> str:
    if not isinstance(value, str) or value not in set(choices):
        raise DemandValidationError(f"Choose {name} from the list.")

    return value


def parse_flag(data: Any, name: str) -> bool:
    value = _object(data).get(name)

    if not isinstance(value, bool):
        raise DemandValidationError(f"{name} must be true or false.")

    return value


def parse_session_id(data: Any) -> str:
    value = _object(data).get("session_id")

    if not isinstance(value, str) or not 0 < len(value) <= 100:
        raise DemandValidationError("The search is not valid.")

    return value
