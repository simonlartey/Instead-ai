"""Asks people if they would want an offer, before it is published.

Only somebody who asked for something like it is asked. The business
sees how many said yes, never who.
"""

from collections.abc import Collection
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy import ColumnElement, Select, and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import InstrumentedAttribute

from app.businesses.changes import record_change
from app.businesses.models import BusinessMember, ChangeAction
from app.catalog.models import Business, BusinessLocation, BusinessStatus
from app.demand.models import Community, ConsumerRequest, RequestStatus
from app.demand.requests import REQUEST_LIFETIME
from app.extensions import db
from app.offers.jobs import add_job
from app.offers.models import (
    LimitedOffer,
    MessageKind,
    OfferInterest,
    OfferState,
)
from app.offers.service import OfferNotFoundError


# After this, a yes says nothing about what somebody wants today.
INTEREST_RETENTION = timedelta(days=180)

# One person, or a column with many of them.
_UserId = int | InstrumentedAttribute[int]


class PersonalOffer(NamedTuple):
    offer: LimitedOffer
    business: Business
    location: BusinessLocation
    time_zone: str
    said_yes: bool


def list_for(
    user_id: int, now: datetime | None = None, held: Collection[int] = ()
) -> list[PersonalOffer]:
    """
    Return the offers that this person can say yes to or use.

    Those they said yes to stay, also if their own request has ended, so
    that they can always take it back. So do the offers in `held`, where
    they have a place, also if the business ended the offer.
    """

    now = now or datetime.now(timezone.utc)
    has_said_yes = said_yes(user_id)

    return [
        PersonalOffer(*row)
        for row in db.session.execute(
            select(LimitedOffer)
            .join(Business, Business.id == LimitedOffer.business_id)
            .join(Community, Community.id == Business.community_id)
            .join(
                BusinessLocation,
                BusinessLocation.id == LimitedOffer.location_id,
            )
            .add_columns(
                Business, BusinessLocation, Community.time_zone, has_said_yes
            )
            .where(
                or_(
                    LimitedOffer.id.in_(held),
                    and_(
                        _is_open(now),
                        or_(has_said_yes, asked_for_it(user_id, now)),
                    ),
                )
            )
            .order_by(LimitedOffer.id.desc())
        )
    ]


def say_yes(
    user_id: int, offer_id: int, now: datetime | None = None
) -> LimitedOffer:
    """
    Count this person once. The last one who is needed makes it ready.

    Only the offer is locked. Somebody who also works for a business
    could otherwise wait for a change there that waits for them.
    """

    now = now or datetime.now(timezone.utc)
    lock_offer(offer_id)
    offer = db.session.scalar(
        find_open(now)
        .where(
            LimitedOffer.id == offer_id,
            LimitedOffer.state != OfferState.PUBLISHED,
            or_(said_yes(user_id), asked_for_it(user_id, now)),
        )
        # Never the one from before the wait.
        .execution_options(populate_existing=True)
    )

    if offer is None:
        db.session.rollback()
        raise OfferNotFoundError

    db.session.execute(
        insert(OfferInterest)
        .values(
            offer_id=offer.id, user_id=user_id, is_synthetic=offer.is_synthetic
        )
        .on_conflict_do_nothing()
    )

    if (
        offer.state == OfferState.COLLECTING
        and offer.interest_goal is not None
        and count_interested([offer.id])[offer.id] >= offer.interest_goal
    ):
        offer.state = OfferState.READY
        offer.version += 1
        # Without a name, because it would tell who said yes last.
        record_change(
            db.session.get_one(Business, offer.business_id),
            None,
            ChangeAction.LIMITED_OFFER_STEP,
            offer.id,
            before={"state": OfferState.COLLECTING},
            after={"state": OfferState.READY, "action": "goal_reached"},
        )
        add_job(offer, MessageKind.READY)

    db.session.commit()

    return offer


def take_back_yes(user_id: int, offer_id: int) -> None:
    """
    Count this person no more. This always works, and is safe to repeat.

    An offer that is ready stays ready. The business sees the lower
    number before it decides.
    """

    # Or somebody who says yes right now would still count this one.
    lock_offer(offer_id)
    db.session.execute(
        delete(OfferInterest).where(
            OfferInterest.offer_id == offer_id,
            OfferInterest.user_id == user_id,
        )
    )
    db.session.commit()


def count_interested(offer_ids: list[int]) -> dict[int, int]:
    """Return the exact numbers. Only `describe_interest` may leave."""

    counts = dict(
        db.session.execute(
            select(OfferInterest.offer_id, func.count())
            .where(OfferInterest.offer_id.in_(offer_ids))
            .group_by(OfferInterest.offer_id)
        )
        .tuples()
        .all()
    )

    return {offer_id: counts.get(offer_id, 0) for offer_id in offer_ids}


def describe_interest(offers: list[LimitedOffer]) -> dict[int, int | None]:
    """
    Return how many people at least want each offer.

    It is None below the smallest group, so nobody can tell if one
    person said yes, or nobody.
    """

    counts = count_interested([offer.id for offer in offers])
    sizes = dict(
        db.session.execute(
            select(Business.id, Community.minimum_group_size)
            .join(Community, Community.id == Business.community_id)
            .where(Business.id.in_({offer.business_id for offer in offers}))
        )
        .tuples()
        .all()
    )

    return {
        offer.id: counts[offer.id]
        // sizes[offer.business_id]
        * sizes[offer.business_id]
        or None
        for offer in offers
    }


def delete_old_interest(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    db.session.execute(
        delete(OfferInterest).where(
            OfferInterest.created_at <= now - INTEREST_RETENTION
        )
    )
    db.session.commit()


def lock_offer(offer_id: int) -> None:
    db.session.scalar(
        select(LimitedOffer.id)
        .where(LimitedOffer.id == offer_id)
        .with_for_update(key_share=True)
    )


def find_open(now: datetime) -> Select[tuple[LimitedOffer]]:
    return (
        select(LimitedOffer)
        .join(Business, Business.id == LimitedOffer.business_id)
        .where(_is_open(now))
    )


def _is_open(now: datetime) -> ColumnElement[bool]:
    return and_(
        Business.status == BusinessStatus.ACTIVE,
        or_(
            # A yes still helps after the goal, until it is published.
            LimitedOffer.state == OfferState.READY,
            and_(
                LimitedOffer.state == OfferState.COLLECTING,
                LimitedOffer.collects_until > now,
            ),
            and_(
                LimitedOffer.state == OfferState.PUBLISHED,
                LimitedOffer.ends_at > now,
            ),
        ),
    )


def said_yes(user_id: _UserId) -> ColumnElement[bool]:
    return (
        select(OfferInterest.offer_id)
        .where(
            OfferInterest.offer_id == LimitedOffer.id,
            OfferInterest.user_id == user_id,
        )
        .exists()
    )


def asked_for_it(user_id: _UserId, now: datetime) -> ColumnElement[bool]:
    """
    Whether an open request of this person fits the offer of the query.

    What the person needs must be part of the need that the offer is
    for. The people of a business can't help it to reach its goal.
    """

    request = ConsumerRequest
    fits = (
        select(request.id)
        .where(
            request.user_id == user_id,
            request.status == RequestStatus.OPEN,
            request.created_at > now - REQUEST_LIFETIME,
            request.community_id == Business.community_id,
            request.category == LimitedOffer.category,
            or_(
                request.time_window.is_(None),
                LimitedOffer.time_window.is_(None),
                request.time_window == LimitedOffer.time_window,
            ),
            or_(
                request.budget_cents.is_(None),
                LimitedOffer.price_cents.is_(None),
                request.budget_cents >= LimitedOffer.price_cents,
            ),
            request.needs.contained_by(LimitedOffer.needs),
        )
        .exists()
    )

    return and_(fits, ~works_there(user_id))


def works_there(user_id: _UserId) -> ColumnElement[bool]:
    return (
        select(BusinessMember.user_id)
        .where(
            BusinessMember.business_id == LimitedOffer.business_id,
            BusinessMember.user_id == user_id,
        )
        .exists()
    )
