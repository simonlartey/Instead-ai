"""Make businesses directly, for tests."""

from datetime import datetime, time, timedelta, timezone

from app.extensions import db
from app.models import (
    Business,
    BusinessLocation,
    CatalogOffering,
    OpeningException,
    OpeningInterval,
)


# The same spot as the area of add_community.
CENTER = {"latitude": 44.5, "longitude": -69.6}


def days_ago(days):
    return datetime.now(timezone.utc) - timedelta(days=days)


def read_span(span):
    """Turn "18:00-02:00" or "closed" into the two columns."""

    if span == "closed":
        return {"opens": None, "closes": None}

    opens, closes = span.split("-")

    return {
        "opens": time.fromisoformat(opens),
        "closes": time.fromisoformat(closes),
    }


def add_location(
    area,
    *,
    name="Test Diner",
    is_synthetic=False,
    status="active",
    hours=None,
    exceptions=None,
    hours_age=0,
    **values,
):
    """Save a business with one location. Hours are {weekday: [spans]}."""

    business = Business(
        community_id=area, is_synthetic=is_synthetic, name=name, status=status
    )
    db.session.add(business)
    db.session.flush()
    location = BusinessLocation(
        business_id=business.id,
        is_synthetic=is_synthetic,
        hours_confirmed_at=None if hours_age is None else days_ago(hours_age),
        **{**CENTER, **values},
    )
    db.session.add(location)
    db.session.flush()
    db.session.add_all(
        OpeningInterval(
            location_id=location.id, weekday=weekday, **read_span(span)
        )
        for weekday, spans in (hours or {}).items()
        for span in spans
    )
    db.session.add_all(
        OpeningException(location_id=location.id, day=day, **read_span(span))
        for day, spans in (exceptions or {}).items()
        for span in spans
    )
    db.session.commit()

    return location.id


def make_offer(location_id, *, age=0, **values):
    return CatalogOffering(
        **{
            "location_id": location_id,
            "is_synthetic": False,
            "category": "meals",
            "source": "owner",
            "availability": "unknown",
            "needs_met": [],
            "needs_not_met": [],
            "confirmed_at": days_ago(age),
            **values,
        }
    )


def add_offer(location_id, **values):
    offer = make_offer(location_id, **values)
    db.session.add(offer)
    db.session.commit()

    return offer
