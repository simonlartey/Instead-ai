"""Shows what came of an offer: who was told, claimed a place and came.

It also puts the need before the offer next to the need after it. That
is what happened, and no proof that the offer changed it. See
docs/adr/0021-results.md.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any, NamedTuple
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from app.catalog.models import Business
from app.demand.models import Community
from app.extensions import db
from app.gaps.evidence import PERIOD
from app.gaps.models import GapDecision
from app.offers.models import (
    ClaimState,
    LimitedOffer,
    MessageKind,
    OfferClaim,
    OfferMessage,
)
from app.offers.service import OfferConflictError, OfferNotFoundError


# Decisions are made each day. If that was missed, a close day will do.
CLOSE = timedelta(days=6)
_NUMBERS = ("asked", "found", "not_found")


class Results(NamedTuple):
    offer: LimitedOffer
    # Rounded down, as people did not choose to be seen by the business.
    told_at_least: int | None
    # Exact. These people came to the business, or were going to.
    claimed: int
    came: int
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    # The first day on which all of the four weeks are after the start.
    after_ready_on: date


def read_results(business: Business, offer_id: int) -> Results:
    offer = db.session.scalar(
        select(LimitedOffer).where(
            LimitedOffer.id == offer_id,
            LimitedOffer.business_id == business.id,
        )
    )

    if offer is None:
        raise OfferNotFoundError

    if offer.published_at is None:
        raise OfferConflictError("This offer was not published yet.")

    community = db.session.get_one(Community, business.community_id)
    start = offer.published_at.astimezone(
        ZoneInfo(community.time_zone)
    ).date()
    # The day of the start belongs to neither, as it has some of both.
    whole = start + PERIOD
    claimed, came = _count_claims(offer)

    return Results(
        offer=offer,
        told_at_least=_count_told(offer, community.minimum_group_size),
        claimed=claimed,
        came=came,
        before=_find_need(
            offer, community, start - timedelta(days=1) - CLOSE,
            start - timedelta(days=1), newest=True,
        ),
        after=_find_need(
            offer, community, whole, whole + CLOSE, newest=False
        ),
        # A day is counted when it is over.
        after_ready_on=whole + timedelta(days=1),
    )


def is_too_early(results: Results, now: datetime | None = None) -> bool:
    community = db.session.scalars(
        select(Community)
        .join(Business, Business.community_id == Community.id)
        .where(Business.id == results.offer.business_id)
    ).one()
    today = (now or datetime.now(timezone.utc)).astimezone(
        ZoneInfo(community.time_zone)
    )

    return today.date() < results.after_ready_on


def _count_told(offer: LimitedOffer, minimum: int) -> int | None:
    """Without those who turned messages off since. Theirs are deleted."""

    people = db.session.scalar(
        select(func.count()).where(
            OfferMessage.offer_id == offer.id,
            OfferMessage.kind == MessageKind.PUBLISHED,
        )
    )

    return (people or 0) // minimum * minimum or None


def _count_claims(offer: LimitedOffer) -> tuple[int, int]:
    """Count people, as somebody can claim again after giving back."""

    claimed, came = db.session.execute(
        select(
            # A used place without a person was somebody of their own.
            func.count(
                func.coalesce(OfferClaim.user_id, -OfferClaim.id).distinct()
            ),
            func.count().filter(OfferClaim.state == ClaimState.REDEEMED),
        ).where(OfferClaim.offer_id == offer.id)
    ).one()

    return claimed, came


def _find_need(
    offer: LimitedOffer,
    community: Community,
    first: date,
    last: date,
    *,
    newest: bool,
) -> dict[str, Any] | None:
    """
    Return what was decided about the need on one of these days.

    Empty numbers mean that fewer people than the smallest group asked.
    None means that nothing was decided about the area at all.
    """

    pick = func.max if newest else func.min
    day = db.session.scalar(
        select(pick(GapDecision.day)).where(
            GapDecision.community_id == community.id,
            GapDecision.day.between(first, last),
        )
    )

    if day is None:
        return None

    decision = db.session.scalar(
        select(GapDecision).where(
            GapDecision.community_id == community.id,
            GapDecision.day == day,
            GapDecision.category == offer.category,
            GapDecision.time_window.is_not_distinct_from(offer.time_window),
            GapDecision.week_part == offer.week_part,
            GapDecision.max_price_cents.is_not_distinct_from(
                offer.max_price_cents
            ),
            GapDecision.needs == offer.needs,
        )
    )

    return {
        "last_day": day.isoformat(),
        **{
            f"{name}_at_least": (
                getattr(decision, f"{name}_at_least") or None
                if decision
                else None
            )
            for name in _NUMBERS
        },
    }
