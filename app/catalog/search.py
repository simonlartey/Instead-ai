"""Find what is offered near a point."""

from typing import NamedTuple

from sqlalchemy import func, select

from app.catalog.geography import make_point
from app.catalog.models import (
    Business,
    BusinessLocation,
    BusinessStatus,
    CatalogOffering,
)
from app.demand.choices import Category
from app.extensions import db


class NearbyOffer(NamedTuple):
    offer: CatalogOffering
    location: BusinessLocation
    business_name: str
    distance_meters: float


def find_offers(
    community_id: int,
    category: Category,
    *,
    latitude: float,
    longitude: float,
    within_meters: float,
) -> list[NearbyOffer]:
    """
    Return the offers up to and at this distance, the nearest first.

    Offers with missing or old information are included, because the
    caller has to see them as not known. An empty list means that the
    catalog knows nothing, not that nothing exists.
    """

    here = make_point(latitude, longitude)
    distance = func.ST_Distance(BusinessLocation.point, here)
    rows = db.session.execute(
        select(CatalogOffering, BusinessLocation, Business.name, distance)
        .join(
            BusinessLocation,
            BusinessLocation.id == CatalogOffering.location_id,
        )
        .join(Business, Business.id == BusinessLocation.business_id)
        .where(
            Business.community_id == community_id,
            Business.status == BusinessStatus.ACTIVE,
            CatalogOffering.category == category,
            func.ST_DWithin(BusinessLocation.point, here, within_meters),
        )
        .order_by(distance, CatalogOffering.id)
    )

    return [NearbyOffer(*row) for row in rows]
