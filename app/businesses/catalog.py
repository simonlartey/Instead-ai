"""Lets the people of a business read and change their own catalog.

The access check has already run, see access.py. Each change still
looks up what it changes together with the business, so an ID of
another business finds nothing.

All changes to one business wait for each other. A version on each
offer stops somebody from replacing a change that they have not seen.
See docs/adr/0014-catalog-changes.md.
"""

from datetime import datetime, timezone
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import func, select

from app.businesses.members import BusinessNotFoundError
from app.businesses.models import BusinessChange, ChangeAction
from app.catalog.models import (
    Business,
    BusinessLocation,
    BusinessStatus,
    CatalogOffering,
    CatalogSource,
)
from app.extensions import db


MAX_OFFERS = 100

_FACTS = (
    "category",
    "price_cents",
    "needs_met",
    "needs_not_met",
    "availability",
)


class CatalogItemNotFoundError(LookupError):
    """Raised if this business has no such offer or location."""


class CatalogConflictError(ValueError):
    """Raised when a change does not fit what is saved now."""


class LocationCatalog(NamedTuple):
    location: BusinessLocation
    offers: list[CatalogOffering]


def read_catalog(business: Business) -> list[LocationCatalog]:
    return [
        _read_location(location)
        for location in db.session.scalars(
            select(BusinessLocation)
            .where(BusinessLocation.business_id == business.id)
            .order_by(BusinessLocation.id)
        ).all()
    ]


def add_offer(
    business: Business,
    user_id: int,
    location_id: int,
    request_id: UUID,
    facts: dict[str, Any],
) -> tuple[CatalogOffering, bool]:
    """
    Add an offer. Return it, and whether it is new.

    The browser makes the request ID. Sending the same request again,
    for example after a lost answer, does not add a second offer.
    """

    _lock(business)
    earlier = db.session.scalar(
        select(BusinessChange).where(
            BusinessChange.business_id == business.id,
            BusinessChange.request_id == request_id,
        )
    )
    after = {"location_id": location_id, **facts}

    if earlier is not None:
        offer = db.session.get(CatalogOffering, earlier.subject_id)

        if offer is None or earlier.after != after:
            raise CatalogConflictError(
                "This request was already used for another offer."
            )

        return offer, False

    location = _find_location(business, location_id)
    count = db.session.scalar(
        select(func.count()).where(CatalogOffering.location_id == location.id)
    )

    if (count or 0) >= MAX_OFFERS:
        raise CatalogConflictError(
            f"A location can have up to {MAX_OFFERS} offers."
        )

    offer = CatalogOffering(
        location_id=location.id,
        is_synthetic=location.is_synthetic,
        source=CatalogSource.OWNER,
        confirmed_at=datetime.now(timezone.utc),
        **facts,
    )
    db.session.add(offer)
    db.session.flush()
    _record(
        business,
        user_id,
        ChangeAction.OFFER_ADDED,
        offer.id,
        after=after,
        request_id=request_id,
    )
    db.session.commit()

    return offer, True


def change_offer(
    business: Business,
    user_id: int,
    offer_id: int,
    version: int,
    facts: dict[str, Any],
) -> CatalogOffering:
    """Replace what is known about an offer. This also confirms it."""

    _lock(business)
    offer = _find_offer(business, offer_id, version)
    before = _read_facts(offer)

    for name, value in facts.items():
        setattr(offer, name, value)

    offer.source = CatalogSource.OWNER
    offer.confirmed_at = datetime.now(timezone.utc)
    offer.version += 1
    _record(
        business,
        user_id,
        ChangeAction.OFFER_CHANGED,
        offer.id,
        before=before,
        after=facts,
    )
    db.session.commit()

    return offer


def delete_offer(
    business: Business, user_id: int, offer_id: int, version: int
) -> None:
    _lock(business)
    offer = _find_offer(business, offer_id, version)
    _record(
        business,
        user_id,
        ChangeAction.OFFER_DELETED,
        offer.id,
        before=_read_facts(offer),
    )
    db.session.delete(offer)
    db.session.commit()


def _lock(business: Business) -> None:
    """Wait for other changes to this business. It must still be open."""

    if (
        db.session.scalar(
            select(Business.id)
            .where(
                Business.id == business.id,
                Business.status == BusinessStatus.ACTIVE,
            )
            # Others may still add rows that only point at it.
            .with_for_update(key_share=True)
        )
        is None
    ):
        raise BusinessNotFoundError


def _find_location(business: Business, location_id: int) -> BusinessLocation:
    location = db.session.scalar(
        select(BusinessLocation).where(
            BusinessLocation.id == location_id,
            BusinessLocation.business_id == business.id,
        )
    )

    if location is None:
        raise CatalogItemNotFoundError

    return location


def _find_offer(
    business: Business, offer_id: int, version: int
) -> CatalogOffering:
    offer = db.session.scalar(
        select(CatalogOffering)
        .join(
            BusinessLocation,
            BusinessLocation.id == CatalogOffering.location_id,
        )
        .where(
            CatalogOffering.id == offer_id,
            BusinessLocation.business_id == business.id,
        )
    )

    if offer is None:
        raise CatalogItemNotFoundError

    _check_version(offer.version, version)

    return offer


def _check_version(saved: int, seen: int) -> None:
    if saved != seen:
        raise CatalogConflictError(
            "Somebody changed this in the meantime. Load it again."
        )


def _read_location(location: BusinessLocation) -> LocationCatalog:
    return LocationCatalog(
        location,
        list(
            db.session.scalars(
                select(CatalogOffering)
                .where(CatalogOffering.location_id == location.id)
                .order_by(CatalogOffering.id)
            )
        ),
    )


def _read_facts(offer: CatalogOffering) -> dict[str, Any]:
    return {name: getattr(offer, name) for name in _FACTS}


def _record(
    business: Business,
    user_id: int,
    action: ChangeAction,
    subject_id: int,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request_id: UUID | None = None,
) -> None:
    """Write down who changed what, in the same transaction."""

    db.session.add(
        BusinessChange(
            business_id=business.id,
            user_id=user_id,
            action=action,
            subject_id=subject_id,
            request_id=request_id,
            before=before,
            after=after,
        )
    )
