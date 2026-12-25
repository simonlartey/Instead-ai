"""How important an opportunity is, and how sure we are.

The two stay apart: a doubt never lowers the score. Everything is made
from numbers that are rounded down already, so a score says nothing new
about people. The formula is explained in docs/adr/0011-opportunities.md.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import log1p

from app.demand.trends import Direction, Trend
from app.gaps.models import Decision
from app.gaps.supply import Cover


# Raise this when the same data would give another score.
SCORE_VERSION = 2

# Set by hand. There are no results yet to learn them from.
WEIGHTS = {"demand": 35, "unmet": 30, "trend": 10}

# Who asks for something says more than who only searches.
ASKED_POINTS = 3
SEARCHED_POINTS = 1

# From this many points on, demand is 100.
FULL_DEMAND = 300

ENOUGH_OFFERS = 3


class Kind(StrEnum):
    # The catalog shows that nothing fits.
    LIKELY_GAP = "likely_gap"
    # Something fits, but only farther away or on some of the days, and
    # most people found nothing. This is not a gap.
    PARTLY_COVERED = "partly_covered"
    # The catalog doesn't know enough, and most people found nothing.
    SAID_NO = "said_no"


# The kinds in the order in which they are shown.
KINDS = (Kind.LIKELY_GAP, Kind.PARTLY_COVERED, Kind.SAID_NO)


class Sureness(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Doubt(StrEnum):
    # Some offers could fit, but their data is missing or old.
    SUPPLY_NOT_KNOWN = "supply_not_known"
    # The decision rests on one or two offers.
    FEW_OFFERS = "few_offers"
    # The data of an offer will soon be too old to count.
    AGING_DATA = "aging_data"
    # Something fits, or fits closer, on other days, and the days are a
    # guess.
    DAYS_MATTER = "days_matter"
    # Too few people said if they found something.
    FEW_ANSWERS = "few_answers"


@dataclass(frozen=True)
class Parts:
    """Each part from 0 to 100. None means that it is not known."""

    demand: int
    unmet: int | None
    trend: int | None

    @property
    def score(self) -> int:
        """Leave out what is not known, and share its weight."""

        known: Mapping[str, int] = {
            name: value
            for name, value in vars(self).items()
            if value is not None
        }
        weights = sum(WEIGHTS[name] for name in known)

        return round(
            sum(WEIGHTS[name] * value for name, value in known.items())
            / weights
        )


def score_parts(
    *, asked: int, searched: int, found: int, not_found: int, trend: Trend
) -> Parts:
    points = ASKED_POINTS * asked + SEARCHED_POINTS * searched
    answers = found + not_found

    return Parts(
        # Ten more people matter less if there are many already.
        demand=min(100, round(100 * log1p(points) / log1p(FULL_DEMAND))),
        unmet=round(100 * not_found / answers) if answers else None,
        trend=_score_trend(trend),
    )


def _score_trend(trend: Trend) -> int | None:
    if trend.direction == Direction.NOT_ENOUGH_DATA:
        return None

    # A change that can be chance doesn't count.
    if trend.direction == Direction.STEADY or trend.change_percent is None:
        return 50

    return max(0, min(100, 50 + trend.change_percent // 2))


def find_kind(
    decision: Decision, cover: Cover, *, found: int, not_found: int
) -> Kind | None:
    """Return None if nothing is missing, or nobody knows."""

    if decision == Decision.LIKELY_GAP:
        return Kind.LIKELY_GAP

    if decision == Decision.SAID_NO:
        return Kind.SAID_NO

    if (
        decision == Decision.MATCHED
        and cover in (Cover.FAR_AWAY, Cover.SOME_DAYS)
        and not_found > found
    ):
        return Kind.PARTLY_COVERED

    return None


def judge_sureness(kind: Kind, doubts: Collection[Doubt]) -> Sureness:
    if kind == Kind.SAID_NO or len(doubts) > 1:
        return Sureness.LOW

    return Sureness.MEDIUM if doubts else Sureness.HIGH
