"""What was read from one sentence."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, TypeVar

from app.demand.choices import Category, Need, TimeWindow


T = TypeVar("T")


class Asks(StrEnum):
    SOMETHING = "something"
    NOTHING = "nothing"
    # It may ask for something, but the category is not clear.
    NOT_SURE = "not_sure"


class Days(StrEnum):
    TODAY = "today"
    WEEKEND = "weekend"


@dataclass(frozen=True)
class Found(Generic[T]):
    value: T
    # The words that it was read from.
    source: str
    # From 0 to 1. Only for comparing readings, it is not a probability.
    sureness: float = 1.0


@dataclass(frozen=True)
class Reading:
    asks: Asks
    category: Found[Category] | None = None
    max_price_cents: Found[int] | None = None
    time_window: Found[TimeWindow] | None = None
    days: Found[Days] | None = None
    needs: tuple[Found[Need], ...] = ()
    # In the words of the sentence, such as "pizza" in "not pizza".
    excluded: tuple[Found[str], ...] = ()
