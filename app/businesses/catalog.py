"""Lets the people of a business read and change their own catalog.

The access check has already run, see access.py. Each change still
looks up what it changes together with the business, so an ID of
another business finds nothing.

All changes to one business wait for each other. A version on each
offer, and on the hours of each location, stops somebody from replacing
a change that they have not seen. See docs/adr/0014-catalog-changes.md.
"""

from collections import defaultdict
from datetime import date, datetime, time, timezone
from typing import Any, NamedTuple
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select

from app.businesses.catalog_schemas import (
    CatalogValidationError,
    NewHours,
    Spans,
)
from app.businesses.members import BusinessNotFoundError
from app.businesses.models import BusinessChange, ChangeAction
from app.catalog.geography import make_point
from app.catalog.models import (
    Business,
    BusinessLocation,
    BusinessStatus,
    CatalogOffering,
    CatalogSource,
    OpeningException,
    OpeningInterval,
)
from app.demand.models import Community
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
    hours: NewHours
    offers: list[CatalogOffering]


def add_business(
    community_id: int, name: str, latitude: float, longitude: float
) -> Business:
    """Add a business with one location, and nothing known about it."""

    community = db.session.get(Community, community_id)
    name = name.strip()

    if community is None:
        raise CatalogValidationError("There is no area with this ID.")

    if not 0 < len(name) <= 120:
        raise CatalogValidationError("The name must have 1 to 120 letters.")

    # Finds numbers in the wrong order too.
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180) or (
        not db.session.scalar(
            select(
                func.ST_DWithin(
                    make_point(latitude, longitude),
                    make_point(community.latitude, community.longitude),
                    community.radius_km * 1000,
                )
            )
        )
    ):
        raise CatalogValidationError(
            f"This point is not within {community.radius_km} km of "
            f"{community.name}."
        )

    business = Business(
        community_id=community.id,
        is_synthetic=community.is_synthetic,
        name=name,
    )
    db.session.add(business)
    db.session.flush()
    db.session.add(
        BusinessLocation(
            business_id=business.id,
            is_synthetic=business.is_synthetic,
            latitude=latitude,
            longitude=longitude,
        )
    )
    db.session.commit()

    return business


def read_catalog(business: Business) -> list[LocationCatalog]:
    today = find_today(business)

    return [
        _read_location(location, today)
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


def change_hours(
    business: Business,
    user_id: int,
    location_id: int,
    version: int,
    hours: NewHours,
) -> LocationCatalog:
    """
    Replace the hours of a location. This also confirms them.

    Special days in the past stay as they were.
    """

    _lock(business)
    location = _find_location(business, location_id)
    _check_version(location.hours_version, version)
    today = find_today(business)
    before = describe_hours(_read_hours(location.id, today))

    db.session.execute(
        delete(OpeningInterval).where(
            OpeningInterval.location_id == location.id
        )
    )
    db.session.execute(
        delete(OpeningException).where(
            OpeningException.location_id == location.id,
            OpeningException.day >= today,
        )
    )
    db.session.add_all(
        OpeningInterval(
            location_id=location.id,
            weekday=weekday,
            opens=opens,
            closes=closes,
        )
        for weekday, spans in enumerate(hours.week)
        if spans is not None
        for opens, closes in _list_rows(spans)
    )
    db.session.add_all(
        OpeningException(
            location_id=location.id, day=day, opens=opens, closes=closes
        )
        for day, spans in hours.days.items()
        for opens, closes in _list_rows(spans)
    )

    is_given = bool(hours.days) or any(
        spans is not None for spans in hours.week
    )
    location.hours_confirmed_at = (
        datetime.now(timezone.utc) if is_given else None
    )
    location.hours_version += 1
    _record(
        business,
        user_id,
        ChangeAction.HOURS_CHANGED,
        location.id,
        before=before,
        after=describe_hours(hours),
    )
    db.session.commit()

    return _read_location(location, today)


def _list_rows(spans: Spans) -> list[tuple[time | None, time | None]]:
    """A closed day has one row without times."""

    return [*spans] or [(None, None)]


def describe_hours(hours: NewHours) -> dict[str, Any]:
    """Return the form that the API reads and answers."""

    return {
        "week": [
            None if spans is None else _describe_spans(spans)
            for spans in hours.week
        ],
        "days": [
            {"day": day.isoformat(), "hours": _describe_spans(spans)}
            for day, spans in sorted(hours.days.items())
        ],
    }


def _describe_spans(spans: Spans) -> list[dict[str, str]]:
    return [
        {"opens": f"{opens:%H:%M}", "closes": f"{closes:%H:%M}"}
        for opens, closes in spans
    ]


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


def find_today(business: Business) -> date:
    """Return the date in the area of this business."""

    zone = db.session.scalar(
        select(Community.time_zone).where(
            Community.id == business.community_id
        )
    )

    return datetime.now(ZoneInfo(zone or "UTC")).date()


def _read_location(
    location: BusinessLocation, today: date
) -> LocationCatalog:
    return LocationCatalog(
        location,
        _read_hours(location.id, today),
        list(
            db.session.scalars(
                select(CatalogOffering)
                .where(CatalogOffering.location_id == location.id)
                .order_by(CatalogOffering.id)
            )
        ),
    )


def _read_hours(location_id: int, today: date) -> NewHours:
    week: list[Spans | None] = [None] * 7
    days: dict[date, Spans] = defaultdict(list)

    for interval in db.session.scalars(
        select(OpeningInterval)
        .where(OpeningInterval.location_id == location_id)
        .order_by(OpeningInterval.opens)
    ):
        spans = week[interval.weekday] or []
        week[interval.weekday] = spans

        if interval.opens is not None and interval.closes is not None:
            spans.append((interval.opens, interval.closes))

    for special in db.session.scalars(
        select(OpeningException)
        .where(
            OpeningException.location_id == location_id,
            OpeningException.day >= today,
        )
        .order_by(OpeningException.day, OpeningException.opens)
    ):
        spans = days[special.day]

        if special.opens is not None and special.closes is not None:
            spans.append((special.opens, special.closes))

    return NewHours(week, dict(days))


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
