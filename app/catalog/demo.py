"""A small invented catalog, with gaps on purpose."""

from collections.abc import Iterable
from datetime import datetime, time, timedelta, timezone
from math import cos, radians
from typing import Any

from sqlalchemy import select, update

from app.catalog.models import (
    Availability,
    Business,
    BusinessLocation,
    BusinessStatus,
    CatalogOffering,
    CatalogSource,
    OpeningException,
    OpeningInterval,
)
from app.demand.choices import Category, Need
from app.demand.models import Community
from app.extensions import db


CLOSED = None
ALL_WEEK = range(7)
WEEKDAYS = range(5)

_YES, _NO = Availability.AVAILABLE, Availability.UNAVAILABLE


def _offer(
    category: Category,
    price: int | None = None,
    met: Iterable[Need] = (),
    not_met: Iterable[Need] = (),
    available: Availability = _YES,
) -> dict[str, Any]:
    return {
        "category": category,
        "price_cents": price,
        "needs_met": list(met),
        "needs_not_met": list(not_met),
        "availability": available,
    }


# Name, meters north and east of the center, days since it was
# confirmed, days since the hours were confirmed (None: never), hours,
# and offers. A weekday that is missing is not known.
DEMO_BUSINESSES: tuple[tuple[Any, ...], ...] = (
    # Everything is known.
    (
        "Invented Noodle Bar",
        (300, 200),
        10,
        10,
        [(ALL_WEEK, "11:00", "22:00")],
        [
            _offer(
                Category.MEALS,
                1400,
                met=(Need.VEGETARIAN, Need.GROUP_FRIENDLY),
                not_met=(Need.DELIVERY, Need.OUTDOOR),
            )
        ],
    ),
    (
        "Invented Night Diner",
        (-2500, 1800),
        20,
        20,
        [((3, 4, 5), "18:00", "02:00"), ((0, 1, 2, 6), CLOSED, CLOSED)],
        [_offer(Category.MEALS, 2400, not_met=(Need.VEGETARIAN,))],
    ),
    (
        "Invented Corner Coffee",
        (150, -250),
        5,
        5,
        [(WEEKDAYS, "07:00", "17:00"), ((5, 6), "08:00", "14:00")],
        [
            _offer(Category.COFFEE, 450, met=(Need.WIFI, Need.OUTLETS)),
            _offer(Category.STUDY_SPACE, 0, not_met=(Need.QUIET,)),
        ],
    ),
    (
        "Invented Reading Room",
        (600, 100),
        15,
        15,
        [(WEEKDAYS, "09:00", "21:00"), ((5, 6), CLOSED, CLOSED)],
        [_offer(Category.STUDY_SPACE, 0, met=(Need.QUIET, Need.WIFI))],
    ),
    # Some of it is missing.
    (
        "Invented Soup Cart",
        (-200, 500),
        12,
        None,
        [],
        [_offer(Category.MEALS, 900, met=(Need.OUTDOOR,))],
    ),
    (
        "Invented Bike Repair",
        (900, -700),
        30,
        30,
        [(WEEKDAYS, "10:00", "18:00")],
        [_offer(Category.REPAIRS)],
    ),
    (
        "Invented Grocery",
        (1500, 1200),
        8,
        8,
        [(ALL_WEEK, "00:00", "00:00")],
        [_offer(Category.GROCERIES, available=Availability.UNKNOWN)],
    ),
    # Not on offer now.
    (
        "Invented Nail Studio",
        (-400, -300),
        9,
        9,
        [((1, 2, 3, 4, 5), "09:00", "17:00"), ((0, 6), CLOSED, CLOSED)],
        [_offer(Category.PERSONAL_CARE, 3000, available=_NO)],
    ),
    # Confirmed too long ago.
    (
        "Invented Old Cinema",
        (700, 900),
        400,
        400,
        [(ALL_WEEK, "13:00", "23:00")],
        [_offer(Category.ENTERTAINMENT, 1100)],
    ),
    # Nothing but a name and a place.
    ("Invented Mystery Shop", (-1000, 400), None, None, [], []),
)
CLOSED_BUSINESS = "Invented Former Bakery"


def add_demo_catalog(community: Community) -> int:
    """
    Add the invented businesses that are missing. Return how many.

    Repeating it also confirms the invented offers again, so that a
    demo does not grow old. It changes nothing that an owner entered.
    """

    if not community.is_synthetic:
        raise ValueError("Only an invented area can have invented offers.")

    now = datetime.now(timezone.utc)
    known = dict(
        db.session.execute(
            select(Business.name, Business.id).where(
                Business.community_id == community.id
            )
        ).tuples().all()
    )
    added = 0

    for name, offset, offer_age, hours_age, hours, offers in DEMO_BUSINESSES:
        if name in known:
            _confirm_again(known[name], now, offer_age, hours_age)
            continue

        _add(community, now, name, offset, offer_age, hours_age, hours, offers)
        added += 1

    if CLOSED_BUSINESS not in known:
        _add(
            community,
            now,
            CLOSED_BUSINESS,
            (100, 100),
            50,
            50,
            [(ALL_WEEK, "07:00", "15:00")],
            [_offer(Category.MEALS, 700)],
            status=BusinessStatus.CLOSED,
        )
        added += 1

    db.session.commit()

    return added


def _add(
    community: Community,
    now: datetime,
    name: str,
    offset: tuple[int, int],
    offer_age: int | None,
    hours_age: int | None,
    hours: list[tuple[Iterable[int], str | None, str | None]],
    offers: list[dict[str, Any]],
    status: BusinessStatus = BusinessStatus.ACTIVE,
) -> None:
    business = Business(
        community_id=community.id, is_synthetic=True, name=name, status=status
    )
    db.session.add(business)
    db.session.flush()

    north, east = offset
    # Close enough for a few kilometers.
    location = BusinessLocation(
        business_id=business.id,
        is_synthetic=True,
        latitude=community.latitude + north / 111_195,
        longitude=community.longitude
        + east / (111_195 * cos(radians(community.latitude))),
        hours_confirmed_at=_ago(now, hours_age),
    )
    db.session.add(location)
    db.session.flush()

    db.session.add_all(
        OpeningInterval(
            location_id=location.id,
            weekday=weekday,
            opens=opens and time.fromisoformat(opens),
            closes=closes and time.fromisoformat(closes),
        )
        for weekdays, opens, closes in hours
        for weekday in weekdays
    )

    if hours:
        # Closed on the next New Year's Day.
        db.session.add(
            OpeningException(
                location_id=location.id,
                day=now.date().replace(year=now.year + 1, month=1, day=1),
            )
        )

    db.session.add_all(
        CatalogOffering(
            location_id=location.id,
            is_synthetic=True,
            source=CatalogSource.SIMULATOR,
            confirmed_at=_ago(now, offer_age),
            **offer,
        )
        for offer in offers
    )


def _confirm_again(
    business_id: int,
    now: datetime,
    offer_age: int | None,
    hours_age: int | None,
) -> None:
    locations = select(BusinessLocation.id).where(
        BusinessLocation.business_id == business_id
    )
    is_invented = (
        CatalogOffering.location_id.in_(locations),
        CatalogOffering.source == CatalogSource.SIMULATOR,
    )

    if offer_age is not None:
        db.session.execute(
            update(CatalogOffering)
            .where(*is_invented)
            .values(confirmed_at=_ago(now, offer_age)),
            execution_options={"synchronize_session": False},
        )

    if hours_age is not None and not db.session.scalar(
        select(CatalogOffering.id)
        .where(
            CatalogOffering.location_id.in_(locations),
            CatalogOffering.source != CatalogSource.SIMULATOR,
        )
        .limit(1)
    ):
        db.session.execute(
            update(BusinessLocation)
            .where(
                BusinessLocation.business_id == business_id,
                # Later versions are from an owner.
                BusinessLocation.hours_version == 1,
            )
            .values(hours_confirmed_at=_ago(now, hours_age)),
            execution_options={"synchronize_session": False},
        )


def _ago(now: datetime, days: int | None) -> datetime | None:
    return None if days is None else now - timedelta(days=days)
