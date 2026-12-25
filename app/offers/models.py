"""Offers for a limited time and number of people, made for one need.

The catalog says what a business has every day. This is something that
it does because people asked for it.
"""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.demand.choices import Category, TimeWindow
from app.demand.models import one_of
from app.extensions import db
from app.gaps.evidence import WeekPart


LARGEST_CAPACITY = 1000
LONGEST_RUN = 60
# As on communities. A goal below it would show how few people there are.
SMALLEST_GOAL = "CASE WHEN is_synthetic THEN 5 ELSE 11 END"


class OfferState(StrEnum):
    # Only the business sees it, and only now its text can change.
    DRAFT = "draft"
    # An admin reads the text of a real offer before people do.
    IN_REVIEW = "in_review"
    # People are asked if they want it.
    COLLECTING = "collecting"
    # Enough people want it, or nobody had to be asked.
    READY = "ready"
    PUBLISHED = "published"
    ENDED = "ended"
    CANCELLED = "cancelled"


class LimitedOffer(db.Model):
    __tablename__ = "limited_offers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "is_synthetic"],
            ["businesses.id", "businesses.is_synthetic"],
            name="fk_limited_offers_business",
            ondelete="CASCADE",
        ),
        # The address belongs to the same business.
        ForeignKeyConstraint(
            ["location_id", "business_id"],
            ["business_locations.id", "business_locations.business_id"],
            name="fk_limited_offers_location",
            ondelete="CASCADE",
        ),
        # Lets a claim name the offer and its business together.
        UniqueConstraint(
            "id", "business_id", name="uq_limited_offers_business"
        ),
        # Real people and invented offers never meet, nor the reverse.
        UniqueConstraint("id", "is_synthetic", name="uq_limited_offers_kind"),
        CheckConstraint(
            one_of("state", OfferState), name="ck_limited_offers_state"
        ),
        CheckConstraint(
            one_of("category", Category), name="ck_limited_offers_category"
        ),
        CheckConstraint(
            one_of("time_window", TimeWindow),
            name="ck_limited_offers_time_window",
        ),
        CheckConstraint(
            one_of("week_part", WeekPart), name="ck_limited_offers_week_part"
        ),
        CheckConstraint(
            "title = btrim(title) AND title <> '' "
            "AND details = btrim(details) AND details <> ''",
            name="ck_limited_offers_text",
        ),
        CheckConstraint(
            "price_cents BETWEEN 0 AND 10000000",
            name="ck_limited_offers_price",
        ),
        CheckConstraint(
            f"capacity BETWEEN 1 AND {LARGEST_CAPACITY}",
            name="ck_limited_offers_capacity",
        ),
        CheckConstraint(
            f"interest_goal BETWEEN {SMALLEST_GOAL} AND {LARGEST_CAPACITY}",
            name="ck_limited_offers_goal",
        ),
        CheckConstraint(
            f"runs_days BETWEEN 1 AND {LONGEST_RUN}",
            name="ck_limited_offers_days",
        ),
        # Nobody sees the text of a real business that no admin has read.
        CheckConstraint(
            "is_synthetic OR reviewed_at IS NOT NULL "
            "OR state IN ('draft', 'in_review', 'cancelled')",
            name="ck_limited_offers_review",
        ),
        CheckConstraint(
            "state <> 'collecting' "
            "OR (interest_goal IS NOT NULL AND collects_until IS NOT NULL)",
            name="ck_limited_offers_collecting",
        ),
        CheckConstraint(
            "(state IN ('published', 'ended')) = (published_at IS NOT NULL) "
            "AND (published_at IS NULL) = (ends_at IS NULL)",
            name="ck_limited_offers_published",
        ),
        Index("ix_limited_offers_business", "business_id", "id"),
        Index("ix_limited_offers_state", "state"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    location_id: Mapped[int] = mapped_column(nullable=False)
    state: Mapped[str] = mapped_column(
        String(20), nullable=False, default=OfferState.DRAFT
    )
    # One more with each change, so that nobody acts on an old one.
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    # The need that it is for. Opportunities are made again each day, so
    # this is a copy and not a reference.
    need_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    time_window: Mapped[str | None] = mapped_column(String(20))
    week_part: Mapped[str] = mapped_column(String(20), nullable=False)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    needs: Mapped[list[str]] = mapped_column(
        ARRAY(String(30)), nullable=False
    )

    title: Mapped[str] = mapped_column(String(80), nullable=False)
    details: Mapped[str] = mapped_column(String(600), nullable=False)
    # What one person pays at the counter. Empty if it differs.
    price_cents: Mapped[int | None] = mapped_column(Integer)
    capacity: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    # Without one, nobody is asked before it is published.
    interest_goal: Mapped[int | None] = mapped_column(SmallInteger)
    runs_days: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    # Why an admin sent it back.
    review_note: Mapped[str | None] = mapped_column(String(300))
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    collects_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    def state_at(self, now: datetime) -> OfferState:
        """Return the state, also if a time has just run out."""

        if (
            self.state == OfferState.PUBLISHED
            and self.ends_at is not None
            and self.ends_at <= now
        ):
            return OfferState.ENDED

        if (
            self.state == OfferState.COLLECTING
            and self.collects_until is not None
            and self.collects_until <= now
        ):
            return OfferState.CANCELLED

        return OfferState(self.state)


class OfferInterest(db.Model):
    """Somebody who would want an offer. Only the number is ever shown."""

    __tablename__ = "offer_interests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["offer_id", "is_synthetic"],
            ["limited_offers.id", "limited_offers.is_synthetic"],
            name="fk_offer_interests_offer",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "is_synthetic"],
            ["users.id", "users.is_synthetic"],
            name="fk_offer_interests_user",
            ondelete="CASCADE",
        ),
        Index("ix_offer_interests_user", "user_id"),
    )

    # Both together, so one person counts once.
    offer_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MessageAgreement(db.Model):
    """
    Somebody who wants messages about offers. Stopping deletes the row.

    It is apart from the agreement to share demand, because one is about
    what we count and the other about what we send.
    """

    __tablename__ = "message_agreements"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    agreed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
