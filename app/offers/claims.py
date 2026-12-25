"""Keeps a place of an offer for somebody, for a limited time.

    held -> redeemed
    held -> cancelled
    held -> expired

Each change locks the offer first. So the places are counted while
nobody else can take or free one. See docs/adr/0019-claims.md.
"""

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update

from app.extensions import db
from app.offers.interest import (
    asked_for_it,
    find_open,
    lock_offer,
    said_yes,
    works_there,
)
from app.offers.models import (
    ClaimState,
    LimitedOffer,
    OfferClaim,
    OfferState,
)
from app.offers.service import OfferNotFoundError


# Long enough to plan a visit, and short enough that somebody else can
# still use a place that is not needed.
HOLD = timedelta(hours=48)
# Nobody can keep a place for weeks by claiming it again and again.
MAX_CLAIMS = 3
CLAIM_RETENTION = timedelta(days=180)


class ClaimRefusedError(ValueError):
    """Raised if this can't be claimed or cancelled now."""


def claim_place(
    user_id: int,
    offer_id: int,
    request_id: UUID,
    now: datetime | None = None,
) -> tuple[OfferClaim, bool]:
    """
    Keep a place for this person. Return it, and whether it is new.

    The same request again returns the same claim, also if it was
    cancelled since. So a late retry never takes a place again. Another
    request returns the place that the person already has.
    """

    lock_offer(offer_id)
    # After the wait, or an offer could end while this one stands in line.
    now = now or datetime.now(timezone.utc)
    claims = _find_claims(user_id, offer_id)
    known = next(
        (
            claim
            for claim in claims
            if claim.request_id == request_id
            or claim.state_at(now) in (ClaimState.HELD, ClaimState.REDEEMED)
        ),
        None,
    )

    if known is not None:
        db.session.rollback()
        return known, False

    offer = db.session.scalar(
        find_open(now)
        .where(
            LimitedOffer.id == offer_id,
            LimitedOffer.state == OfferState.PUBLISHED,
            or_(said_yes(user_id), asked_for_it(user_id, now)),
            # Also if they started to work there after they said yes.
            ~works_there(user_id),
        )
        # Never the one from before the wait.
        .execution_options(populate_existing=True)
    )

    if offer is None or offer.ends_at is None:
        db.session.rollback()
        raise OfferNotFoundError

    _close_expired(offer_id, now)

    if len(claims) >= MAX_CLAIMS:
        db.session.rollback()
        raise ClaimRefusedError(
            f"You can claim the same offer up to {MAX_CLAIMS} times."
        )

    if count_taken([offer_id], now)[offer_id] >= offer.capacity:
        db.session.rollback()
        raise ClaimRefusedError(
            "All places are taken. Somebody may still give one back."
        )

    claim = OfferClaim(
        offer_id=offer.id,
        business_id=offer.business_id,
        user_id=user_id,
        is_synthetic=offer.is_synthetic,
        request_id=request_id,
        created_at=now,
        expires_at=min(now + HOLD, offer.ends_at),
    )
    db.session.add(claim)
    db.session.commit()

    return claim, True


def cancel_claim(
    user_id: int, claim_id: int, now: datetime | None = None
) -> OfferClaim:
    """Give the place back, so that somebody else can have it."""

    claim = lock_claim(user_id, claim_id)
    now = now or datetime.now(timezone.utc)
    state = claim.state_at(now)

    if state == ClaimState.REDEEMED:
        db.session.rollback()
        raise ClaimRefusedError("This was already used.")

    if state == ClaimState.HELD:
        claim.state = ClaimState.CANCELLED
        claim.closed_at = now
        db.session.commit()

    return claim


def lock_claim(user_id: int, claim_id: int) -> OfferClaim:
    """Lock the offer, and then read what this person has of it."""

    offer_id = db.session.scalar(
        select(OfferClaim.offer_id).where(
            OfferClaim.id == claim_id, OfferClaim.user_id == user_id
        )
    )

    if offer_id is None:
        db.session.rollback()
        raise OfferNotFoundError

    lock_offer(offer_id)
    claim = db.session.scalar(
        select(OfferClaim)
        .where(OfferClaim.id == claim_id, OfferClaim.user_id == user_id)
        .execution_options(populate_existing=True)
    )

    if claim is None:
        db.session.rollback()
        raise OfferNotFoundError

    return claim


def list_held(
    user_id: int, now: datetime | None = None
) -> dict[int, OfferClaim]:
    """Return the places that this person has or used, by offer."""

    now = now or datetime.now(timezone.utc)

    return {
        claim.offer_id: claim
        for claim in db.session.scalars(
            select(OfferClaim).where(
                OfferClaim.user_id == user_id, _takes_place(now)
            )
        )
    }


def count_taken(
    offer_ids: list[int], now: datetime | None = None
) -> dict[int, int]:
    """Count the places that are held or used. One that ran out is free."""

    now = now or datetime.now(timezone.utc)
    counts = dict(
        db.session.execute(
            select(OfferClaim.offer_id, func.count())
            .where(OfferClaim.offer_id.in_(offer_ids), _takes_place(now))
            .group_by(OfferClaim.offer_id)
        )
        .tuples()
        .all()
    )

    return {offer_id: counts.get(offer_id, 0) for offer_id in offer_ids}


def delete_old_claims(now: datetime | None = None) -> None:
    """An offer runs for up to 60 days, so none of these is still open."""

    now = now or datetime.now(timezone.utc)
    db.session.execute(
        delete(OfferClaim).where(
            OfferClaim.created_at <= now - CLAIM_RETENTION
        )
    )
    db.session.commit()


def _find_claims(user_id: int, offer_id: int) -> list[OfferClaim]:
    return list(
        db.session.scalars(
            select(OfferClaim)
            .where(
                OfferClaim.offer_id == offer_id, OfferClaim.user_id == user_id
            )
            .order_by(OfferClaim.id.desc())
            .execution_options(populate_existing=True)
        )
    )


def _close_expired(offer_id: int, now: datetime) -> None:
    """
    Write down which claims of this offer ran out.

    They are free without it, as each reader looks at the time. But the
    database allows one held claim for each person.
    """

    db.session.execute(
        update(OfferClaim)
        .where(
            OfferClaim.offer_id == offer_id,
            OfferClaim.state == ClaimState.HELD,
            OfferClaim.expires_at <= now,
        )
        .values(state=ClaimState.EXPIRED, closed_at=OfferClaim.expires_at)
        .execution_options(synchronize_session=False)
    )


def _takes_place(now: datetime) -> ColumnElement[bool]:
    return or_(
        OfferClaim.state == ClaimState.REDEEMED,
        and_(OfferClaim.state == ClaimState.HELD, OfferClaim.expires_at > now),
    )
