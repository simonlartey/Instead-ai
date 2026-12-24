"""Decides for each need whether something is missing, and saves it.

The catalog decides. What people answer can only make the result more
careful, and a sentence alone never shows a gap.
"""

from collections.abc import Collection
from datetime import date, datetime, timedelta, timezone
from typing import Any, NamedTuple

from sqlalchemy import delete, func, select

from app.demand.choices import Category
from app.demand.models import Community
from app.extensions import db
from app.gaps.evidence import (
    Evidence,
    GroupedNeed,
    collect_evidence,
    last_finished_day,
)
from app.gaps.models import Decision, GapDecision
from app.gaps.supply import CheckedOffer, Cover, Supply, check_supply


# Raise this when the same data would give another decision.
FORMULA_VERSION = 1

KEPT_DAYS = 180

# Any number that no other code uses for a lock.
_LOCK = 5_201_302


class DecidedNeed(NamedTuple):
    need: GroupedNeed
    evidence: Evidence
    supply: Supply
    decision: Decision


def decide(
    need: GroupedNeed, cover: Cover, evidence: Evidence, minimum: int
) -> Decision:
    # A sentence can be read wrong, and "something else" can be anything.
    if len(evidence.asked) < minimum or need.category == Category.OTHER:
        return Decision.UNCLEAR

    if cover == Cover.UNKNOWN:
        return (
            Decision.SAID_NO
            if _are_most(evidence.not_found, evidence.found, minimum)
            else Decision.SUPPLY_UNKNOWN
        )

    if cover != Cover.NONE:
        return Decision.MATCHED

    # They find something that the catalog doesn't know.
    if _are_most(evidence.found, evidence.not_found, minimum):
        return Decision.UNCLEAR

    return Decision.LIKELY_GAP


def _are_most(
    these: Collection[str], others: Collection[str], minimum: int
) -> bool:
    return len(these) >= minimum and len(these) > len(others)


def decide_needs(
    community: Community, day: date, now: datetime | None = None
) -> list[DecidedNeed]:
    """Decide for each need of enough people, without saving anything."""

    minimum = community.minimum_group_size
    decided = []

    for need, evidence in collect_evidence(community, day).items():
        if max(len(evidence.asked), len(evidence.wrote)) >= minimum:
            supply = check_supply(community, need.to_wish(), now)
            decision = decide(need, supply.cover, evidence, minimum)
            decided.append(DecidedNeed(need, evidence, supply, decision))

    return decided


def make_decisions(now: datetime | None = None) -> int:
    """
    Decide again for every area, up to the last finished day.

    A second run on the same day replaces the first one. Return how many
    decisions were saved.
    """

    now = now or datetime.now(timezone.utc)
    # One run at a time.
    db.session.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    count = 0

    for community in db.session.scalars(
        select(Community).order_by(Community.id)
    ).all():
        day = last_finished_day(community, now)
        db.session.execute(
            delete(GapDecision).where(
                GapDecision.community_id == community.id,
                (GapDecision.day == day)
                | (GapDecision.day < day - timedelta(days=KEPT_DAYS)),
            )
        )

        for need, evidence, supply, decision in decide_needs(
            community, day, now
        ):
            db.session.add(
                GapDecision(
                    community_id=community.id,
                    day=day,
                    formula_version=FORMULA_VERSION,
                    decision=decision,
                    **need._asdict()
                    | {"needs": list(need.needs)}
                    | _describe_supply(supply)
                    | _count(evidence, community.minimum_group_size),
                )
            )
            count += 1

    db.session.commit()

    return count


def count_decisions() -> list[tuple[str, str, int]]:
    """Count the newest decisions of each area."""

    newest = (
        select(
            GapDecision.community_id, func.max(GapDecision.day).label("day")
        )
        .group_by(GapDecision.community_id)
        .subquery()
    )

    return [
        (row[0], row[1], row[2])
        for row in db.session.execute(
            select(Community.name, GapDecision.decision, func.count())
            .join(Community, Community.id == GapDecision.community_id)
            .join(
                newest,
                (newest.c.community_id == GapDecision.community_id)
                & (newest.c.day == GapDecision.day),
            )
            .group_by(Community.name, GapDecision.decision)
            .order_by(Community.name, GapDecision.decision)
        )
    ]


def _count(evidence: Evidence, minimum: int) -> dict[str, int]:
    """Round down to a multiple of the smallest group."""

    return {
        f"{name}_at_least": len(people) // minimum * minimum
        for name, people in vars(evidence).items()
    }


def _describe_supply(supply: Supply) -> dict[str, Any]:
    return {
        "cover": supply.cover,
        "covered_weekdays": list(supply.covered_weekdays),
        "unknown_weekdays": list(supply.unknown_weekdays),
        "offers": len(supply.offers),
        "known_offers": supply.known_offers,
        "checked_offers": [_describe_offer(item) for item in supply.offers],
    }


def _describe_offer(offer: CheckedOffer) -> dict[str, Any]:
    return {
        "offering_id": offer.offering_id,
        "distance_meters": offer.distance_meters,
        "fits": {str(day): answer for day, answer in offer.fits.items()},
        "problems": {
            name: {"answer": fact.answer, "reason": fact.reason}
            for name, fact in offer.problems.items()
        },
    }
