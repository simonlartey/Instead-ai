"""Score the order of opportunities against the answers of the towns.

    python -m evaluation.opportunities --split choosing

It needs DATABASE_URL and a migrated database without the towns. It
loads them, ranks, and removes them again. What the numbers mean is in
docs/evaluation.md.
"""

import argparse
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

from sqlalchemy import select

from app import create_app
from app.demand.models import Community
from app.demand.totals import find_wrong_totals, recount
from app.extensions import db
from app.gaps.decisions import make_decisions
from app.gaps.evidence import WEEKDAYS_OF, WeekPart
from app.gaps.models import GapDecision
from app.opportunities.finding import list_opportunities, make_opportunities
from app.opportunities.models import Opportunity
from app.opportunities.scoring import KINDS, Kind
from evaluation.metrics import ndcg_at_k
from evaluation.reading import note_final_use
from simulation.generate import generate
from simulation.load import load_towns, remove_towns
from simulation.stories import TOWNS, Split


FINAL_USES = Path(__file__).parent / "data" / "final_opportunities.json"

SEEDS = (1, 2, 3, 4, 5)

# People who miss something, for the grades 3, 2 and 1. Written down
# before anything was scored.
GRADES = ((40, 3), (20, 2), (1, 1))


class Item(NamedTuple):
    """One need that people ask for in a town, with its right grade."""

    case: str
    grade: int
    asked: int
    searched: int
    found: int
    not_found: int
    # The part of the offers with clear answers.
    known: float
    # Empty if the system doesn't call it an opportunity.
    score: int | None
    kind: Kind | None

    @property
    def place(self) -> int:
        """Likely gaps first, for sorting from high to low."""

        return -KINDS.index(self.kind) if self.kind else -len(KINDS)

    @property
    def is_known(self) -> bool:
        return self.kind != Kind.SAID_NO

    @property
    def said_no(self) -> float:
        return self.not_found / max(1, self.found + self.not_found)


Order = Callable[[Sequence[Item]], list[Item]]


def grade(case: dict[str, Any]) -> int:
    """Say how much is missing: the people, times the part not covered."""

    missing = case["recent_people"] * case["unmet_percent"] / 100

    return next((grade for limit, grade in GRADES if missing >= limit), 0)


def sort_all(key: Callable[[Item], float]) -> Order:
    return lambda items: sorted(items, key=key, reverse=True)


def sort_found(key: Callable[[Item], Any]) -> Order:
    """Sort only what the system calls an opportunity."""

    return lambda items: sorted(
        (item for item in items if item.score is not None),
        key=key,
        reverse=True,
    )


def with_quality(item: Item) -> float:
    """The first design: 5 more points of weight for a known catalog."""

    return (75 * (item.score or 0) + 5 * 100 * item.known) / 80


ORDERS: dict[str, Order] = {
    "all needs, by searches": sort_all(lambda item: item.searched),
    "all needs, by people": sort_all(lambda item: item.asked),
    "opportunities, by people": sort_found(lambda item: item.asked),
    "expected customers": sort_found(
        lambda item: item.asked * item.said_no
    ),
    "version 1": lambda items: sort_found(
        lambda item: (item.place, item.score)
    )([item for item in items if item.kind != Kind.PARTLY_COVERED]),
    "version 2": sort_found(lambda item: (item.place, item.score)),
    "version 2, mixed": sort_found(lambda item: (item.is_known, item.score)),
    "version 2, with quality": sort_found(
        lambda item: (item.place, with_quality(item))
    ),
}


def score_order(items: Sequence[Item], order: Order, k: int = 5) -> float:
    return ndcg_at_k(
        [item.grade for item in order(items)],
        [item.grade for item in items],
        k,
    )


# Running it


def find_case(
    decision: GapDecision, cases: Iterable[dict[str, Any]]
) -> dict[str, Any] | None:
    """Find the story that this need belongs to."""

    return next(
        (
            case
            for case in cases
            if decision.asked_at_least
            and decision.category == case["category"]
            and decision.time_window == case["time_window"]
            and decision.max_price_cents == case["max_price_cents"]
            and decision.needs == case["needs"]
            and set(WEEKDAYS_OF[WeekPart(decision.week_part)])
            & set(case["days"])
        ),
        None,
    )


def make_items(
    decisions: Iterable[GapDecision],
    opportunities: Iterable[Opportunity],
    cases: Sequence[dict[str, Any]],
) -> list[Item]:
    found = {item.decision_id: item for item in opportunities}

    return [
        Item(
            case=case["id"],
            grade=grade(case),
            asked=decision.asked_at_least,
            searched=decision.searched_at_least,
            found=decision.found_at_least,
            not_found=decision.not_found_at_least,
            known=decision.known_offers / max(1, decision.offers),
            score=found[decision.id].score if decision.id in found else None,
            kind=found[decision.id].kind if decision.id in found else None,
        )
        for decision in decisions
        if (case := find_case(decision, cases)) is not None
    ]


def run(profile: str, seed: int, split: Split) -> list[Item]:
    """Return the needs of both towns in one list."""

    world, answers = generate(profile, seed)

    if load_towns(world) is None:
        raise SystemExit("The towns are there already. Use another database.")

    try:
        # The worker would do this.
        recount(find_wrong_totals()[1])
        db.session.commit()
        make_decisions()
        make_opportunities()
        items = []

        for key, town in TOWNS.items():
            community = db.session.scalars(
                select(Community).filter_by(name=town.name)
            ).one()
            items += make_items(
                db.session.scalars(
                    select(GapDecision)
                    .filter_by(community_id=community.id)
                    .order_by(GapDecision.id)
                ),
                list_opportunities(community),
                [
                    case
                    for case in answers.cases
                    if case["town"] == key and case["split"] == split
                ],
            )

        return items
    finally:
        db.session.rollback()
        remove_towns()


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
        runs = [run(options.profile, seed, split) for seed in options.seeds]

    # Noted before anything is shown. A run that fails is not a use.
    if options.final is not None:
        times = note_final_use(options.final, FINAL_USES)
        print(f"The final stories were scored {times} times.")

    print_report(runs)

    return 0


def print_report(runs: Sequence[list[Item]]) -> None:
    print("Needs, with grade and score in each version of the towns:")

    for case in sorted({item.case for items in runs for item in items}):
        same = [
            [item for item in items if item.case == case] for items in runs
        ]
        shown = " | ".join(
            " ".join(
                f"{item.grade}:{'-' if item.score is None else item.score}"
                for item in items
            )
            for items in same
        )
        print(f"  {case:14} {shown}")

    print("NDCG@5, the average and the lowest:")

    for name, order in ORDERS.items():
        scores = [score_order(items, order) for items in runs]
        print(f"  {name:28}{mean(scores):.2f}  {min(scores):.2f}")


if __name__ == "__main__":
    raise SystemExit(main())
