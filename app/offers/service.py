"""Lets a business write an offer.

A change locks the business and then the offer, always in this order.
So the version and the record are saved without another change in
between. See docs/adr/0014-catalog-changes.md.
"""

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select

from app.businesses.changes import lock_business, record_change
from app.businesses.models import BusinessChange, ChangeAction
from app.catalog.models import Business, BusinessLocation
from app.extensions import db
from app.offers.models import LimitedOffer, OfferState
from app.offers.schemas import OfferValidationError
from app.opportunities.reading import find_opportunity


MAX_OPEN_OFFERS = 20

_DONE = (OfferState.ENDED, OfferState.CANCELLED)
_FACTS = (
    "location_id",
    "title",
    "details",
    "price_cents",
    "capacity",
    "interest_goal",
    "runs_days",
)


class OfferNotFoundError(LookupError):
    """Raised if this business has no such offer."""


class OfferConflictError(ValueError):
    """Raised when a change does not fit the offer as it is now."""


def list_offers(business: Business) -> list[LimitedOffer]:
    """Return the offers of this business, the newest first."""

    return list(
        db.session.scalars(
            select(LimitedOffer)
            .where(LimitedOffer.business_id == business.id)
            .order_by(LimitedOffer.id.desc())
        )
    )


def create_offer(
    business: Business,
    user_id: int,
    need_id: UUID,
    request_id: UUID,
    facts: dict[str, Any],
) -> tuple[LimitedOffer, bool]:
    """
    Add a draft for an opportunity. Return it, and whether it is new.

    The same request again returns the first draft.
    """

    lock_business(business)
    after = {"need_id": str(need_id), **facts}
    earlier = db.session.scalar(
        select(BusinessChange).where(
            BusinessChange.business_id == business.id,
            BusinessChange.request_id == request_id,
        )
    )

    if earlier is not None:
        if (
            earlier.action != ChangeAction.LIMITED_OFFER_ADDED
            or earlier.after != after
        ):
            raise OfferConflictError(
                "This request was already used for something else."
            )

        return _find(business, earlier.subject_id), False

    if _count_open(business) >= MAX_OPEN_OFFERS:
        raise OfferConflictError(
            f"A business can have up to {MAX_OPEN_OFFERS} open offers."
        )

    need = find_opportunity(business, need_id).decision
    _check_location(business, facts["location_id"])
    offer = LimitedOffer(
        business_id=business.id,
        is_synthetic=business.is_synthetic,
        need_id=need_id,
        category=need.category,
        time_window=need.time_window,
        week_part=need.week_part,
        max_price_cents=need.max_price_cents,
        needs=need.needs,
        **facts,
    )
    db.session.add(offer)
    db.session.flush()
    record_change(
        business,
        user_id,
        ChangeAction.LIMITED_OFFER_ADDED,
        offer.id,
        after=after,
        request_id=request_id,
    )
    db.session.commit()

    return offer, True


def change_draft(
    business: Business,
    user_id: int,
    offer_id: int,
    version: int,
    facts: dict[str, Any],
) -> LimitedOffer:
    lock_business(business)
    offer = _find(business, offer_id)
    _check_version(offer, version)

    # What people or an admin have read must stay what it was.
    if offer.state != OfferState.DRAFT:
        raise OfferConflictError("Only a draft can be changed.")

    _check_location(business, facts["location_id"])
    before = {name: getattr(offer, name) for name in _FACTS}

    for name, value in facts.items():
        setattr(offer, name, value)

    offer.version += 1
    record_change(
        business,
        user_id,
        ChangeAction.LIMITED_OFFER_CHANGED,
        offer.id,
        before=before,
        after=facts,
    )
    db.session.commit()

    return offer


def _find(business: Business, offer_id: int) -> LimitedOffer:
    """Find it together with the business, and lock it."""

    offer = db.session.scalar(
        select(LimitedOffer)
        .where(
            LimitedOffer.id == offer_id,
            LimitedOffer.business_id == business.id,
        )
        .with_for_update(key_share=True)
        # Never the one from before the wait.
        .execution_options(populate_existing=True)
    )

    if offer is None:
        raise OfferNotFoundError

    return offer


def _check_location(business: Business, location_id: int) -> None:
    if not db.session.scalar(
        select(BusinessLocation.id).where(
            BusinessLocation.id == location_id,
            BusinessLocation.business_id == business.id,
        )
    ):
        raise OfferValidationError("Choose one of your own locations.")


def _check_version(offer: LimitedOffer, seen: int) -> None:
    if offer.version != seen:
        raise OfferConflictError(
            "Somebody changed this in the meantime. Load it again."
        )


def _count_open(business: Business) -> int:
    now = datetime.now(timezone.utc)

    return sum(
        offer.state_at(now) not in _DONE for offer in list_offers(business)
    )
