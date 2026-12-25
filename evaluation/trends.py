"""Score trends and forecasts of weekly demand in the invented towns.

    python -m evaluation.trends --split choosing

It needs DATABASE_URL and a migrated database without the towns. It
loads them, counts, and removes them again. What the numbers mean is in
docs/evaluation.md.
"""

import argparse
from collections.abc import Callable, Iterable, Sequence
from math import sqrt
from pathlib import Path
from statistics import mean
from typing import NamedTuple

from sqlalchemy import select

from app import create_app
from app.demand.models import Community
from app.demand.totals import find_wrong_totals, recount
from app.demand.trends import (
    ENOUGH_A_WEEK,
    Direction,
    judge_trend,
    read_weeks,
)
from app.extensions import db
from evaluation.reading import note_final_use
from simulation.generate import generate
from simulation.load import load_towns, remove_towns
from simulation.stories import CASES, TOWNS, Case, Split


FINAL_USES = Path(__file__).parent / "data" / "final_trends.json"

SEEDS = (1, 2, 3, 4, 5)

# Weeks that a forecast needs before it.
HISTORY = 4

Forecast = Callable[[Sequence[int]], float]


def same_as_last(weeks: Sequence[int]) -> float:
    return weeks[-1]


def average_of(count: int) -> Forecast:
    return lambda weeks: mean(weeks[-count:])


def smooth(share: float) -> Forecast:
    """Give each older week a smaller part, starting with the first."""

    def forecast(weeks: Sequence[int]) -> float:
        level = float(weeks[0])

        for week in weeks[1:]:
            level += share * (week - level)

        return level

    return forecast


FORECASTS: dict[str, Forecast] = {
    "same as last week": same_as_last,
    "average of 2 weeks": average_of(2),
    "average of 4 weeks": average_of(4),
    "average of 6 weeks": average_of(6),
    "smoothing, 0.2": smooth(0.2),
    "smoothing, 0.4": smooth(0.4),
}


class Series(NamedTuple):
    """The weeks of one category in one version of a town."""

    town: str
    category: str
    # Whether the story changes from week to week.
    has_pattern: bool
    weeks: list[int]

    def list_starts(self) -> list[int]:
        """
        Return each week that has enough weeks before it.

        Only the past decides, so a forecast never sees its answer.
        """

        return [
            index
            for index in range(len(self.weeks))
            if index >= HISTORY
            and mean(self.weeks[index - HISTORY : index]) >= ENOUGH_A_WEEK
        ]


class Errors(NamedTuple):
    average: float
    # Large misses count more here.
    squared: float


def measure(series: Iterable[Series], forecast: Forecast) -> Errors | None:
    """Forecast each week from the weeks before it."""

    misses = [
        forecast(item.weeks[:index]) - item.weeks[index]
        for item in series
        for index in item.list_starts()
    ]

    if not misses:
        return None

    return Errors(
        mean(abs(miss) for miss in misses),
        sqrt(mean(miss**2 for miss in misses)),
    )


def list_trends(series: Iterable[Series]) -> list[Direction]:
    """Judge each week that has enough weeks before it."""

    trends = [
        judge_trend(item.weeks[: index + 1])
        for item in series
        for index in range(len(item.weeks))
    ]

    return [
        trend.direction
        for trend in trends
        if trend.direction != Direction.NOT_ENOUGH_DATA
    ]


# Running it


def list_stories(split: Split) -> dict[tuple[str, str], list[Case]]:
    """Return the stories of each category that is in this split only."""

    stories: dict[tuple[str, str], list[Case]] = {}

    for case in CASES:
        stories.setdefault((case.town, case.category), []).append(case)

    return {
        key: cases
        for key, cases in stories.items()
        if {case.split for case in cases} == {split}
    }


def read_series(profile: str, seed: int, split: Split) -> list[Series]:
    world, _ = generate(profile, seed)

    if load_towns(world) is None:
        raise SystemExit("The towns are there already. Use another database.")

    try:
        # The worker would do this.
        recount(find_wrong_totals()[1])
        db.session.commit()
        weeks = {
            key: read_weeks(
                db.session.scalars(
                    select(Community).filter_by(name=town.name)
                ).one()
            )
            for key, town in TOWNS.items()
        }
    finally:
        db.session.rollback()
        remove_towns()

    return [
        Series(
            town,
            category,
            any("season" in case.happens for case in cases),
            weeks[town][cases[0].category],
        )
        for (town, category), cases in list_stories(split).items()
    ]


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split", choices=["tuning", "choosing"], default="choosing"
    )
    parser.add_argument("--profile", default="demo")
    parser.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    parser.add_argument(
        "--final",
        metavar="REASON",
        help="score the final stories, only when everything is chosen",
    )
    options = parser.parse_args(arguments)
    split = Split(options.split)

    if options.final is not None:
        if not options.final.strip():
            parser.error("Say why the final stories are scored.")

        split = Split.FINAL

    with create_app().app_context():
        series = [
            item
            for seed in options.seeds
            for item in read_series(options.profile, seed, split)
        ]

    # Noted before anything is shown. A run that fails is not a use.
    if options.final is not None:
        times = note_final_use(options.final, FINAL_USES)
        print(f"The final stories were scored {times} times.")

    print_report(series)

    return 0


def print_report(series: Sequence[Series]) -> None:
    print("Weeks with enough history:")

    for key in dict.fromkeys((item.town, item.category) for item in series):
        same = [item for item in series if item[:2] == key]
        starts = sum(len(item.list_starts()) for item in same)
        print(f"  {' '.join(key):28}{starts:4}")

    print("Forecast of the next week, average miss and squared miss:")

    for name, forecast in FORECASTS.items():
        errors = measure(series, forecast)
        shown = (
            "not enough data"
            if errors is None
            else f"{errors.average:6.1f}{errors.squared:6.1f}"
        )
        print(f"  {name:20}{shown}")

    for title, has_pattern in (
        ("Trends where demand stays the same", False),
        ("Trends where it changes", True),
    ):
        found = list_trends(
            item for item in series if item.has_pattern == has_pattern
        )
        print(
            f"{title}: {found.count(Direction.UP)} up, "
            f"{found.count(Direction.DOWN)} down, of {len(found)}"
        )


if __name__ == "__main__":
    raise SystemExit(main())
