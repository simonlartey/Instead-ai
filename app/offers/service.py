"""Lets a business write an offer and take it from step to step.

A change locks the business and then the offer, always in this order.
So the version, the step and the record are saved without another change
in between. See docs/adr/0016-offer-steps.md.
"""

from datetime import datetime, time, timedelta, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app.businesses.changes import lock_business, record_change
from app.businesses.models import BusinessChange, ChangeAction
from app.catalog.models import Business, BusinessLocation
from app.demand.models import Community
from app.extensions import db
from app.offers.jobs import add_job_for
from app.offers.models import LimitedOffer, OfferState
from app.offers.schemas import OfferValidationError
from app.offers.steps import Action, find_target, is_allowed
from app.opportunities.reading import find_opportunity


MAX_OPEN_OFFERS = 20
# As long as a request, so the people who asked can still answer.
COLLECT_DAYS = 30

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


def list_locations(business: Business) -> list[int]:
    """Return the locations in the order of the catalog."""

    return list(
        db.session.scalars(
            select(BusinessLocation.id)
            .where(BusinessLocation.business_id == business.id)
            .order_by(BusinessLocation.id)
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


def take_step(
    business: Business,
    user_id: int,
    offer_id: int,
    version: int,
    action: Action,
    note: str | None = None,
    now: datetime | None = None,
) -> LimitedOffer:
    """
    Do one step, from the version that the person saw.

    If exactly this step was done from that version already, the answer
    got lost or two people clicked at once. Then nothing is left to do.
    """

    now = now or datetime.now(timezone.utc)
    lock_business(business)
    offer = _find(business, offer_id)
    target = find_target(offer, action)

    if offer.version == version + 1 and _last_action(offer) == action:
        return offer

    _check_version(offer, version)
    state = offer.state_at(now)

    if not is_allowed(state, action):
        raise OfferConflictError(
            f"This is not possible while the offer is {_name(state)}."
        )

    _enter(business, offer, target, now)

    if action == Action.SEND_BACK:
        offer.review_note = note
    elif action == Action.APPROVE:
        offer.reviewed_at = now
        offer.review_note = None

    offer.version += 1
    record_change(
        business,
        user_id,
        ChangeAction.LIMITED_OFFER_STEP,
        offer.id,
        before={"state": state},
        after={"state": target, "action": action, "note": note},
    )
    db.session.commit()

    return offer


def list_for_review() -> list[tuple[LimitedOffer, Business]]:
    """Return what waits for an admin, the oldest first."""

    return [
        (offer, business)
        for offer, business in db.session.execute(
            select(LimitedOffer, Business)
            .join(Business, Business.id == LimitedOffer.business_id)
            .where(LimitedOffer.state == OfferState.IN_REVIEW)
            .order_by(LimitedOffer.id)
        )
    ]


def find_business_of(offer_id: int) -> Business:
    """Only for an admin, who may see each offer in review."""

    business = db.session.scalar(
        select(Business)
        .join(LimitedOffer, LimitedOffer.business_id == Business.id)
        .where(LimitedOffer.id == offer_id)
    )

    if business is None:
        raise OfferNotFoundError

    return business


def _enter(
    business: Business, offer: LimitedOffer, state: OfferState, now: datetime
) -> None:
    # Looked up first. The database checks the state and times together,
    # so nothing may be read while only one of them is set.
    zone = _find_zone(business)
    offer.state = state

    if state == OfferState.COLLECTING:
        offer.collects_until = _end_of_day(zone, now, COLLECT_DAYS)
    elif state == OfferState.PUBLISHED:
        offer.published_at = now
        offer.ends_at = _end_of_day(zone, now, offer.runs_days)
    elif state == OfferState.ENDED:
        offer.ends_at = now

    add_job_for(offer, state)


def _find_zone(business: Business) -> ZoneInfo:
    community = db.session.get_one(Community, business.community_id)

    return ZoneInfo(community.time_zone)


def _end_of_day(zone: ZoneInfo, now: datetime, days: int) -> datetime:
    """Return midnight in the area, after so many days with today."""

    last = now.astimezone(zone).date() + timedelta(days=days)

    return datetime.combine(last, time(), zone)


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


def _last_action(offer: LimitedOffer) -> str | None:
    change = db.session.scalar(
        select(BusinessChange)
        .where(
            BusinessChange.business_id == offer.business_id,
            BusinessChange.subject_id == offer.id,
            BusinessChange.action.in_(
                (
                    ChangeAction.LIMITED_OFFER_CHANGED,
                    ChangeAction.LIMITED_OFFER_STEP,
                )
            ),
        )
        .order_by(BusinessChange.id.desc())
        .limit(1)
    )

    return change and (change.after or {}).get("action")


def _count_open(business: Business) -> int:
    now = datetime.now(timezone.utc)

    return sum(
        offer.state_at(now) not in _DONE for offer in list_offers(business)
    )


def _name(state: OfferState) -> str:
    return state.replace("_", " ")
