"""Score the decisions about gaps against the answers of the towns.

    python -m evaluation.gaps --split choosing

It needs DATABASE_URL and a migrated database without the towns. It
loads them, decides, and removes them again. What the numbers mean is in
docs/evaluation.md.
"""

import argparse
import random
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timezone
from itertools import product
from pathlib import Path
from typing import Any, NamedTuple

from sqlalchemy import delete, select, update

from app import create_app
from app.catalog.facts import Answer
from app.demand.models import Community
from app.extensions import db
from app.gaps.decisions import DecidedNeed, decide, decide_needs
from app.gaps.evidence import WEEKDAYS_OF, Evidence, last_finished_day
from app.gaps.models import Decision
from app.gaps.supply import Cover, check_supply
from app.models import Business, BusinessLocation, CatalogOffering
from evaluation.reading import note_final_use
from simulation.generate import generate
from simulation.load import load_towns, remove_towns
from simulation.stories import TOWNS, Split, Truth


FINAL_USES = Path(__file__).parent / "data" / "final_gaps.json"

SEEDS = (1, 2, 3, 4, 5)
SHARES = (0.1, 0.25, 0.5, 0.75)
ROUNDS = 10

# Fewer than this found something. Set on the tuning stories, where any
# number from 0.2 to 0.7 is right each time.
FOUND_LIMIT = 0.5


class Judged(NamedTuple):
    """One need of the answer key, and what the system said about it."""

    case: str
    truth: Truth
    decisions: frozenset[Decision]
    covers: frozenset[Cover]
    baseline: bool

    @property
    def is_called_gap(self) -> bool:
        return Decision.LIKELY_GAP in self.decisions


class Score(NamedTuple):
    right: int
    called: int
    real: int

    @property
    def precision(self) -> float | None:
        return self.right / self.called if self.called else None

    @property
    def recall(self) -> float | None:
        return self.right / self.real if self.real else None


def judge(case: dict[str, Any], decided: Iterable[DecidedNeed]) -> Judged:
    """Find the decisions about this need. There is one or two."""

    found = [
        item
        for item in decided
        if item.evidence.asked
        and item.need.category == case["category"]
        and item.need.time_window == case["time_window"]
        and item.need.max_price_cents == case["max_price_cents"]
        and list(item.need.needs) == case["needs"]
        and set(WEEKDAYS_OF[item.need.week_part]) & set(case["days"])
    ]

    return Judged(
        case=case["id"],
        truth=Truth(case["truth"]),
        decisions=frozenset(item.decision for item in found),
        covers=frozenset(item.supply.cover for item in found),
        baseline=any(is_gap_by_searches(item.evidence) for item in found),
    )


def is_gap_by_searches(evidence: Evidence, minimum: int = 5) -> bool:
    """The simple way: many people search, and few find something."""

    answers = len(evidence.found) + len(evidence.not_found)

    return (
        len(evidence.searched) >= minimum
        and answers >= minimum
        and len(evidence.found) / answers < FOUND_LIMIT
    )


def score(
    judged: Iterable[Judged], is_called: Callable[[Judged], bool]
) -> Score:
    """Count gaps. A need that is partly covered is not one."""

    rows = [(is_called(item), item.truth == Truth.GAP) for item in judged]

    return Score(
        right=sum(called and real for called, real in rows),
        called=sum(called for called, _ in rows),
        real=sum(real for _, real in rows),
    )


# Taking away what the catalog knows


def forget_prices(offers: Sequence[int]) -> None:
    _change(offers, price_cents=None)


def forget_everything_else(offers: Sequence[int]) -> None:
    _change(
        offers, availability="unknown", needs_met=[], needs_not_met=[]
    )


def make_old(offers: Sequence[int]) -> None:
    locations = select(CatalogOffering.location_id).where(
        CatalogOffering.id.in_(offers)
    )
    old = CatalogOffering.confirmed_at - db.text("interval '1 year'")
    _change(offers, confirmed_at=old)
    db.session.execute(
        update(BusinessLocation)
        .where(BusinessLocation.id.in_(locations))
        .values(
            hours_confirmed_at=BusinessLocation.hours_confirmed_at
            - db.text("interval '1 year'")
        ),
        execution_options={"synchronize_session": False},
    )


def leave_out(offers: Sequence[int]) -> None:
    db.session.execute(
        delete(CatalogOffering).where(CatalogOffering.id.in_(offers)),
        execution_options={"synchronize_session": False},
    )


def _change(offers: Sequence[int], **values: Any) -> None:
    db.session.execute(
        update(CatalogOffering)
        .where(CatalogOffering.id.in_(offers))
        .values(**values),
        execution_options={"synchronize_session": False},
    )


DAMAGES = {
    "no price": forget_prices,
    "availability and needs not known": forget_everything_else,
    "old": make_old,
    "missing in the catalog": leave_out,
}


def decide_with_damage(
    community: Community,
    decided: Iterable[DecidedNeed],
    damage: Callable[[Sequence[int]], None],
    offers: Sequence[int],
) -> list[DecidedNeed]:
    """Damage these offers, decide again, and put them back."""

    change = db.session.begin_nested()

    try:
        damage(offers)
        db.session.expire_all()
        again = []

        for item in decided:
            supply = check_supply(community, item.need.to_wish())
            again.append(
                item._replace(
                    supply=supply,
                    decision=decide(
                        item.need,
                        supply.cover,
                        item.evidence,
                        community.minimum_group_size,
                    ),
                )
            )

        return again
    finally:
        change.rollback()
        db.session.expire_all()


def _list_offers(community: Community) -> Sequence[int]:
    return db.session.scalars(
        select(CatalogOffering.id)
        .join(
            BusinessLocation,
            BusinessLocation.id == CatalogOffering.location_id,
        )
        .join(Business, Business.id == BusinessLocation.business_id)
        .where(Business.community_id == community.id)
        .order_by(CatalogOffering.id)
    ).all()


# Running it


class Run(NamedTuple):
    judged: list[Judged]
    damaged: dict[str, list[Judged]]
    # Needs of too few people that were still shown. Always empty.
    leaked: list[str]


def run(profile: str, seed: int, split: Split, rounds: int) -> Run:
    world, answers = generate(profile, seed)

    if load_towns(world) is None:
        raise SystemExit("The towns are there already. Use another database.")

    try:
        return _run(answers.cases, split, rounds, seed)
    finally:
        db.session.rollback()
        remove_towns()


def _run(
    cases: list[dict[str, Any]], split: Split, rounds: int, seed: int
) -> Run:
    result = Run([], {}, [])

    for key, town in TOWNS.items():
        community = db.session.scalars(
            select(Community).filter_by(name=town.name)
        ).one()
        now = datetime.now(timezone.utc)
        decided = decide_needs(community, last_finished_day(community, now))
        own = [
            case
            for case in cases
            if case["town"] == key and case["split"] == split
        ]
        shown = [case for case in own if case["can_be_shown"]]
        result.judged.extend(judge(case, decided) for case in shown)
        result.leaked.extend(
            case["id"]
            for case in own
            if not case["can_be_shown"] and judge(case, decided).decisions
        )
        wanted = [
            item
            for item in decided
            if any(judge(case, [item]).decisions for case in shown)
        ]

        offers = _list_offers(community)

        for name, share, number in product(DAMAGES, SHARES, range(rounds)):
            chance = random.Random(f"{seed} {name} {share} {number}")
            some = chance.sample(offers, round(len(offers) * share))
            again = decide_with_damage(
                community, wanted, DAMAGES[name], some
            )
            result.damaged.setdefault(f"{name}, {share:.0%}", []).extend(
                judge(case, again) for case in shown
            )

        # The worst case: just the offers that fit are missing.
        fitting = {
            offer.offering_id
            for item in wanted
            for offer in item.supply.offers
            if Answer.YES in offer.fits.values()
        }
        again = decide_with_damage(
            community, wanted, leave_out, sorted(fitting)
        )
        result.damaged.setdefault(
            "every offer that fits is missing", []
        ).extend(judge(case, again) for case in shown)

    return result


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--split", choices=["tuning", "choosing"], default="choosing"
    )
    parser.add_argument("--profile", default="demo")
    parser.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    parser.add_argument("--rounds", type=int, default=ROUNDS)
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
        runs = [
            run(options.profile, seed, split, options.rounds)
            for seed in options.seeds
        ]

    # Noted before anything is shown. A run that fails is not a use.
    if options.final is not None:
        times = note_final_use(options.final, FINAL_USES)
        print(f"The final stories were scored {times} times.")

    print_report(runs)

    return 0


def print_report(runs: Sequence[Run]) -> None:
    judged = [item for one in runs for item in one.judged]
    print(
        f"{len({item.case for item in judged})} needs, each in "
        f"{len(runs)} versions of the towns"
    )

    for case in sorted({item.case for item in judged}):
        same = [item for item in judged if item.case == case]
        said = Counter(
            " and ".join(sorted(item.decisions)) or "too few people"
            for item in same
        )
        covers = sorted({cover for item in same for cover in item.covers})
        print(
            f"  {case:14} {same[0].truth:8} "
            f"{', '.join(f'{name} {count}' for name, count in said.items())}"
            f" ({', '.join(covers)}); searches alone: gap in "
            f"{sum(item.baseline for item in same)}"
        )

    _print_score("Catalog", score(judged, lambda item: item.is_called_gap))
    _print_score("Searches", score(judged, lambda item: item.baseline))
    print(f"Shown about too few people: {sum(len(r.leaked) for r in runs)}")
    print("With damaged offers:")

    for name in runs[0].damaged:
        items = [item for one in runs for item in one.damaged[name]]
        real = [item for item in items if item.truth == Truth.GAP]
        others = [item for item in items if item.truth != Truth.GAP]
        print(
            f"  {name:38} gaps found "
            f"{_part(sum(item.is_called_gap for item in real), len(real))}, "
            f"false gaps "
            f"{_part(sum(i.is_called_gap for i in others), len(others))}, "
            f"supply not known "
            f"{_part(sum(_is_unknown(item) for item in items), len(items))}, "
            f"unclear {sum(Decision.UNCLEAR in i.decisions for i in items)}"
        )


def _is_unknown(item: Judged) -> bool:
    return Cover.UNKNOWN in item.covers


def _part(count: int, total: int) -> str:
    return f"{count}/{total}"


def _print_score(name: str, result: Score) -> None:
    def show(value: float | None) -> str:
        return "none" if value is None else f"{value:.2f}"

    print(
        f"{name:9} precision {show(result.precision)} "
        f"({result.right} of {result.called}), "
        f"recall {show(result.recall)} ({result.right} of {result.real})"
    )


if __name__ == "__main__":
    raise SystemExit(main())
