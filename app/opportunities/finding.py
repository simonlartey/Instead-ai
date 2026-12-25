"""Makes opportunities from the newest decisions about gaps."""

from collections.abc import Iterable
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid5

from flask import current_app
from sqlalchemy import ScalarSelect, delete, func, select
from sqlalchemy.orm import contains_eager

from app.catalog.models import BusinessLocation, CatalogOffering
from app.demand.choices import (
    BUDGET_LABELS,
    CATEGORY_LABELS,
    NEED_LABELS,
    TIME_WINDOW_LABELS,
    Category,
    Need,
    TimeWindow,
)
from app.demand.models import Community
from app.demand.trends import Trend, judge_trend, read_weeks
from app.extensions import db
from app.gaps.evidence import GroupedNeed, WeekPart
from app.gaps.models import GapDecision
from app.gaps.supply import Cover, check_supply
from app.needs.models import NeedGroup
from app.opportunities.models import Opportunity, kind_of
from app.opportunities.scoring import (
    ENOUGH_OFFERS,
    KINDS,
    SCORE_VERSION,
    Doubt,
    Kind,
    judge_sureness,
    score_parts,
)


RELATED_GROUPS = 3

# Any number that no other code uses for a lock.
_LOCK = 5_201_304

# Any fixed value. Another one would change every ID.
_NEEDS = UUID("5d0b7c1e-3f64-4c1b-9a52-7e8d2f6a9c03")

_OTHER_DAYS = {
    WeekPart.WEEKDAYS: WeekPart.WEEKEND,
    WeekPart.WEEKEND: WeekPart.WEEKDAYS,
}


def make_opportunities(now: datetime | None = None) -> int:
    """
    Score what is missing in each area again, and return how many.

    Only the newest decisions count. A second run replaces the first.
    """

    now = now or datetime.now(timezone.utc)
    # One run at a time.
    db.session.execute(select(func.pg_advisory_xact_lock(_LOCK)))
    count = 0

    for community in db.session.scalars(
        select(Community).order_by(Community.id)
    ).all():
        decisions = _load_decisions(community)
        db.session.execute(
            delete(Opportunity).where(
                Opportunity.decision_id.in_(
                    [decision.id for decision in decisions]
                )
            )
        )
        weeks = read_weeks(community, now) if decisions else {}

        for decision in decisions:
            kind = kind_of(decision)

            if kind is None:
                continue

            trend = judge_trend(weeks[Category(decision.category)])
            db.session.add(_make(community, decision, kind, trend, now))
            count += 1

    db.session.commit()

    return count


def list_opportunities(community: Community) -> list[Opportunity]:
    """
    Return the newest ones, the most important first.

    Likely gaps come first, and what the catalog doesn't know comes
    last, whatever the scores are. The checked offers of a decision are
    read when somebody asks for them.
    """

    found = db.session.scalars(
        select(Opportunity)
        .join(Opportunity.decision)
        .where(
            GapDecision.community_id == community.id,
            GapDecision.day == _newest_day(community),
        )
        .options(
            contains_eager(Opportunity.decision).defer(
                # The largest part by far, and only one page shows it.
                GapDecision.checked_offers
            )
        )
    )

    return sorted(found, key=_place)


def _place(item: Opportunity) -> tuple[Any, ...]:
    return (
        KINDS.index(item.kind) if item.kind else len(KINDS),
        -item.score,
        -item.decision.asked_at_least,
        # This only keeps the order the same each time.
        item.need_id,
    )


def list_related_groups(decision: GapDecision) -> list[NeedGroup]:
    """
    Return what people write about this category with the same needs.

    This is a detail to read, and it never changes a score. The groups
    know no price, time or days.
    """

    return list(
        db.session.scalars(
            select(NeedGroup)
            .where(
                NeedGroup.community_id == decision.community_id,
                NeedGroup.category == decision.category,
                NeedGroup.needs == decision.needs,
                NeedGroup.people_at_least > 0,
            )
            .order_by(NeedGroup.people_at_least.desc(), NeedGroup.id)
            .limit(RELATED_GROUPS)
        )
    )


def make_need_id(decision: GapDecision) -> UUID:
    """
    Return the same ID for the same need in the same area.

    The rows are made again each day, but a link should keep working.
    """

    values = (
        decision.community_id,
        decision.category,
        decision.time_window,
        decision.week_part,
        decision.max_price_cents,
        *decision.needs,
    )

    return uuid5(_NEEDS, " ".join(map(str, values)))


def describe_need(decision: GapDecision) -> str:
    parts = [CATEGORY_LABELS[Category(decision.category)]]

    if decision.time_window is not None:
        parts.append(TIME_WINDOW_LABELS[TimeWindow(decision.time_window)])

    if decision.max_price_cents is not None:
        parts.append(BUDGET_LABELS[decision.max_price_cents])

    parts += [NEED_LABELS[Need(need)] for need in decision.needs]

    return ", ".join([*parts, decision.week_part])


def _newest_day(community: Community) -> ScalarSelect[date]:
    return (
        select(func.max(GapDecision.day))
        .where(GapDecision.community_id == community.id)
        .scalar_subquery()
    )


def _load_decisions(community: Community) -> list[GapDecision]:
    return list(
        db.session.scalars(
            select(GapDecision).where(
                GapDecision.community_id == community.id,
                GapDecision.day == _newest_day(community),
            )
        )
    )


def _make(
    community: Community,
    decision: GapDecision,
    kind: Kind,
    trend: Trend,
    now: datetime,
) -> Opportunity:
    parts = score_parts(
        asked=decision.asked_at_least,
        searched=decision.searched_at_least,
        found=decision.found_at_least,
        not_found=decision.not_found_at_least,
        trend=trend,
    )
    doubts = list(_find_doubts(community, decision, now))

    return Opportunity(
        decision_id=decision.id,
        need_id=make_need_id(decision),
        score=parts.score,
        score_version=SCORE_VERSION,
        **vars(parts),
        direction=trend.direction,
        change_percent=trend.change_percent,
        sureness=judge_sureness(kind, doubts),
        doubts=doubts,
    )


def _find_doubts(
    community: Community, decision: GapDecision, now: datetime
) -> Iterable[Doubt]:
    if decision.cover == Cover.UNKNOWN or decision.unknown_weekdays:
        yield Doubt.SUPPLY_NOT_KNOWN

    if decision.known_offers < ENOUGH_OFFERS:
        yield Doubt.FEW_OFFERS

    if _is_aging(decision, now):
        yield Doubt.AGING_DATA

    if _do_days_matter(community, decision, now):
        yield Doubt.DAYS_MATTER

    if not decision.found_at_least + decision.not_found_at_least:
        yield Doubt.FEW_ANSWERS


def _is_aging(decision: GapDecision, now: datetime) -> bool:
    """Say if data of an offer is older than half of the time it counts."""

    offer, hours = db.session.execute(
        select(
            func.min(CatalogOffering.confirmed_at),
            func.min(BusinessLocation.hours_confirmed_at),
        )
        .join(
            BusinessLocation,
            BusinessLocation.id == CatalogOffering.location_id,
        )
        .where(
            CatalogOffering.id.in_(
                [offer["offering_id"] for offer in decision.checked_offers]
            )
        )
    ).one()
    # Without a time, the opening hours don't count.
    dates = [offer, hours if decision.time_window else None]
    fresh_days = current_app.config.get("CATALOG_FRESH_DAYS", 90)

    limit = now - timedelta(days=fresh_days / 2)

    return any(moment and moment < limit for moment in dates)


def _do_days_matter(
    community: Community, decision: GapDecision, now: datetime
) -> bool:
    if decision.cover == Cover.SOME_DAYS:
        return True

    need = GroupedNeed(
        Category(decision.category),
        TimeWindow(decision.time_window) if decision.time_window else None,
        _OTHER_DAYS[WeekPart(decision.week_part)],
        decision.max_price_cents,
        tuple(Need(need) for need in decision.needs),
    )
    cover = check_supply(community, need.to_wish(), now).cover

    better = {Cover.FULL, Cover.SOME_DAYS}

    if decision.cover != Cover.FAR_AWAY:
        better.add(Cover.FAR_AWAY)

    return cover in better
