"""How much the catalog knows. It never says how much really exists."""

from typing import NamedTuple

from sqlalchemy import func, select

from app.catalog.facts import fresh_between
from app.catalog.models import (
    Business,
    BusinessLocation,
    BusinessStatus,
    CatalogOffering,
    OpeningInterval,
)
from app.demand.models import Community
from app.extensions import db


class Coverage(NamedTuple):
    category: str
    offers: int
    with_price: int
    with_hours: int
    fresh_offers: int
    fresh_hours: int


def measure_coverage() -> list[tuple[str, list[Coverage]]]:
    """Count, for each area and category, the offers and what is known."""

    # Hours count as known when all seven weekdays are given.
    has_hours = (
        select(func.count(OpeningInterval.weekday.distinct()))
        .where(OpeningInterval.location_id == BusinessLocation.id)
        .scalar_subquery()
        == 7
    ) & BusinessLocation.hours_confirmed_at.is_not(None)
    fresh = fresh_between()
    rows = db.session.execute(
        select(
            Business.community_id,
            CatalogOffering.category,
            func.count(),
            func.count(CatalogOffering.price_cents),
            func.count().filter(has_hours),
            func.count().filter(
                CatalogOffering.confirmed_at.between(*fresh)
            ),
            func.count().filter(
                BusinessLocation.hours_confirmed_at.between(*fresh)
            ),
        )
        .join(
            BusinessLocation,
            BusinessLocation.id == CatalogOffering.location_id,
        )
        .join(Business, Business.id == BusinessLocation.business_id)
        .where(Business.status == BusinessStatus.ACTIVE)
        .group_by(Business.community_id, CatalogOffering.category)
        .order_by(CatalogOffering.category)
    ).all()

    return [
        (name, [Coverage(*row[1:]) for row in rows if row[0] == community_id])
        for community_id, name in db.session.execute(
            select(Community.id, Community.name).order_by(Community.name)
        )
    ]
