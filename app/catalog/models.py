"""What local businesses offer, where and when.

Only invented data and what owners enter themselves. Nothing from
Google may be saved here. See docs/adr/0007-catalog.md.

"Not known" is never saved as "no". An empty price, a need in neither
list, a weekday without a row and "unknown" all mean not known.
"""

from datetime import date, datetime, time
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    Double,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.catalog.geography import Geography
from app.demand.choices import CURRENCY, Category, Need
from app.demand.models import one_of
from app.extensions import db


class BusinessStatus(StrEnum):
    ACTIVE = "active"
    # For good. Its offers are not counted as supply.
    CLOSED = "closed"


class Availability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class CatalogSource(StrEnum):
    OWNER = "owner"
    SIMULATOR = "simulator"


_NEEDS = ", ".join(repr(str(need)) for need in Need)

# Seconds of one day that a row with hours takes. A closed day takes
# all of it. The part after midnight is not checked, so an evening may
# run into a day that is marked as closed.
_START = "COALESCE(EXTRACT(epoch FROM opens), 0)::bigint"
_END = (
    "CASE WHEN closes > opens "
    "THEN EXTRACT(epoch FROM closes)::bigint ELSE 86400 END"
)


def _no_overlap(table: str, first_second: str) -> ExcludeConstraint:
    """Refuse two rows for the same time, or hours on a closed day."""

    return ExcludeConstraint(
        (
            text(
                f"int8range({first_second} + {_START}, "
                f"{first_second} + {_END})"
            ),
            "&&",
        ),
        name=f"ex_{table}_overlap",
    )


class Business(db.Model):
    __tablename__ = "businesses"
    __table_args__ = (
        # An invented business fits only an invented area, and a real
        # one only a real area.
        ForeignKeyConstraint(
            ["community_id", "is_synthetic"],
            ["communities.id", "communities.is_synthetic"],
            name="fk_businesses_community",
        ),
        UniqueConstraint("id", "is_synthetic", name="uq_businesses_kind"),
        CheckConstraint(
            "name = btrim(name) AND name <> ''", name="ck_businesses_name"
        ),
        CheckConstraint(
            one_of("status", BusinessStatus), name="ck_businesses_status"
        ),
        # Real businesses can share a name.
        Index(
            "uq_businesses_invented_name",
            "community_id",
            "name",
            unique=True,
            postgresql_where=text("is_synthetic"),
        ),
        Index("ix_businesses_community", "community_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=BusinessStatus.ACTIVE
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class BusinessLocation(db.Model):
    """One address. Its time zone is that of the area."""

    __tablename__ = "business_locations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "is_synthetic"],
            ["businesses.id", "businesses.is_synthetic"],
            name="fk_business_locations_business",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "id", "is_synthetic", name="uq_business_locations_kind"
        ),
        # Lets an offer name the location and its business together.
        UniqueConstraint(
            "id", "business_id", name="uq_business_locations_business"
        ),
        CheckConstraint(
            "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180",
            name="ck_business_locations_point",
        ),
        CheckConstraint(
            "service_radius_meters BETWEEN 0 AND 200000",
            name="ck_business_locations_radius",
        ),
        Index("ix_business_locations_business", "business_id"),
        Index(
            "ix_business_locations_point", "point", postgresql_using="gist"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    # PostGIS would quietly move a wrong latitude into range, so it is
    # made from the two checked numbers.
    point: Mapped[object] = mapped_column(
        Geography(),
        Computed(
            "geography(st_setsrid(st_makepoint(longitude, latitude), 4326))",
            persisted=True,
        ),
        nullable=False,
    )
    # How far it delivers or travels. 0 means that people come to it,
    # and empty means not known.
    service_radius_meters: Mapped[int | None] = mapped_column(Integer)
    # Empty if nobody has given the hours.
    hours_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # One more with each change by an owner, also of special days.
    hours_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )


class CatalogOffering(db.Model):
    """Something in a fixed category that people can get at a location."""

    __tablename__ = "catalog_offerings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["location_id", "is_synthetic"],
            ["business_locations.id", "business_locations.is_synthetic"],
            name="fk_catalog_offerings_location",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            one_of("category", Category), name="ck_catalog_offerings_category"
        ),
        CheckConstraint(
            "price_cents BETWEEN 0 AND 10000000",
            name="ck_catalog_offerings_price",
        ),
        CheckConstraint(
            f"currency = '{CURRENCY}'", name="ck_catalog_offerings_currency"
        ),
        CheckConstraint(
            f"needs_met <@ ARRAY[{_NEEDS}]::varchar[] "
            f"AND needs_not_met <@ ARRAY[{_NEEDS}]::varchar[] "
            "AND NOT needs_met && needs_not_met",
            name="ck_catalog_offerings_needs",
        ),
        CheckConstraint(
            one_of("availability", Availability),
            name="ck_catalog_offerings_availability",
        ),
        CheckConstraint(
            one_of("source", CatalogSource),
            name="ck_catalog_offerings_source",
        ),
        CheckConstraint(
            "source <> 'simulator' OR is_synthetic",
            name="ck_catalog_offerings_simulator",
        ),
        Index("ix_catalog_offerings_location", "location_id", "category"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    location_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    # The least that one person usually pays. 0 is free, and empty is
    # not known.
    price_cents: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default=CURRENCY
    )
    # A need in neither list is not known.
    needs_met: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False, default=list
    )
    needs_not_met: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False, default=list
    )
    availability: Mapped[str] = mapped_column(
        String(20), nullable=False, default=Availability.UNKNOWN
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # One more with each change by an owner.
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )


class _Hours:
    """
    From when to when, in local time.

    Both empty means closed all day. An end that is not after the start
    is on the next day, so equal times mean 24 hours.
    """

    id: Mapped[int] = mapped_column(primary_key=True)
    opens: Mapped[time | None] = mapped_column(Time)
    closes: Mapped[time | None] = mapped_column(Time)


def _hours_rules(table: str, first_second: str) -> tuple:
    return (
        ForeignKeyConstraint(
            ["location_id"],
            ["business_locations.id"],
            name=f"fk_{table}_location",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "(opens IS NULL) = (closes IS NULL)", name=f"ck_{table}_hours"
        ),
        # PostgreSQL also accepts 24:00, which means 00:00 here.
        CheckConstraint(
            "opens < '24:00' AND closes < '24:00'",
            name=f"ck_{table}_midnight",
        ),
        _no_overlap(table, first_second),
    )


class OpeningInterval(_Hours, db.Model):
    """Hours that repeat each week. No row for a weekday: not known."""

    __tablename__ = "opening_intervals"
    __table_args__ = (
        *_hours_rules(
            "opening_intervals",
            "location_id::bigint * 604800 + weekday * 86400",
        ),
        CheckConstraint(
            "weekday BETWEEN 0 AND 6", name="ck_opening_intervals_weekday"
        ),
        Index("ix_opening_intervals_location", "location_id"),
    )

    location_id: Mapped[int] = mapped_column(nullable=False)
    # 0 is Monday, as in Python.
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)


class OpeningException(_Hours, db.Model):
    """Hours of one date, such as a holiday, instead of the usual ones."""

    __tablename__ = "opening_exceptions"
    __table_args__ = (
        *_hours_rules(
            "opening_exceptions",
            "location_id::bigint * 8640000000 "
            "+ (day - DATE '2000-01-01') * 86400::bigint",
        ),
        CheckConstraint(
            "day BETWEEN '2000-01-01' AND '2199-12-31'",
            name="ck_opening_exceptions_day",
        ),
        Index("ix_opening_exceptions_location", "location_id", "day"),
    )

    location_id: Mapped[int] = mapped_column(nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
