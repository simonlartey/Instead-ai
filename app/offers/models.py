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
    LargeBinary,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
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


class ClaimState(StrEnum):
    # A place is kept for this person until the time runs out.
    HELD = "held"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    # They came. This is final.
    REDEEMED = "redeemed"


class OfferClaim(db.Model):
    """One of the places of an offer, kept for one person."""

    __tablename__ = "offer_claims"
    __table_args__ = (
        # The business is on each claim, so none is ever looked up by a
        # number alone.
        ForeignKeyConstraint(
            ["offer_id", "business_id"],
            ["limited_offers.id", "limited_offers.business_id"],
            name="fk_offer_claims_business",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["offer_id", "is_synthetic"],
            ["limited_offers.id", "limited_offers.is_synthetic"],
            name="fk_offer_claims_offer",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "is_synthetic"],
            ["users.id", "users.is_synthetic"],
            name="fk_offer_claims_user",
            ondelete="CASCADE",
        ),
        # Makes it safe to send a request again.
        UniqueConstraint(
            "offer_id",
            "user_id",
            "request_id",
            name="uq_offer_claims_request",
        ),
        # Lets a redemption name the claim and its business together.
        UniqueConstraint("id", "business_id", name="uq_offer_claims_business"),
        # A code belongs to one place of one business.
        UniqueConstraint(
            "business_id", "code_hash", name="uq_offer_claims_code"
        ),
        # Never two places for one person, whatever the code does.
        Index(
            "uq_offer_claims_person",
            "offer_id",
            "user_id",
            unique=True,
            postgresql_where=text("state IN ('held', 'redeemed')"),
        ),
        CheckConstraint(
            one_of("state", ClaimState), name="ck_offer_claims_state"
        ),
        CheckConstraint(
            "(state = 'held') = (closed_at IS NULL)",
            name="ck_offer_claims_closed",
        ),
        CheckConstraint(
            "expires_at > created_at", name="ck_offer_claims_time"
        ),
        CheckConstraint(
            "user_id IS NOT NULL OR "
            "(state = 'redeemed' AND code_hash IS NULL)",
            name="ck_offer_claims_user",
        ),
        Index("ix_offer_claims_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(nullable=False)
    business_id: Mapped[int] = mapped_column(nullable=False)
    # Empty if the place was used and the account is gone.
    user_id: Mapped[int | None]
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    # The code itself is never saved. Empty until somebody opens it.
    code_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    state: Mapped[str] = mapped_column(
        String(20), nullable=False, default=ClaimState.HELD
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # When it was cancelled, redeemed or ran out.
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    def state_at(self, now: datetime) -> ClaimState:
        """Return the state, also if the time has just run out."""

        if self.state == ClaimState.HELD and self.expires_at <= now:
            return ClaimState.EXPIRED

        return ClaimState(self.state)


class OfferRedemption(db.Model):
    """
    A place that was used. The key allows one for each claim.

    It says who of the business took the code, and when. What somebody
    paid is not our business.
    """

    __tablename__ = "offer_redemptions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["claim_id", "business_id"],
            ["offer_claims.id", "offer_claims.business_id"],
            name="fk_offer_redemptions_claim",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "business_id", "request_id", name="uq_offer_redemptions_request"
        ),
    )

    claim_id: Mapped[int] = mapped_column(
        primary_key=True, autoincrement=False
    )
    business_id: Mapped[int] = mapped_column(nullable=False)
    # Empty if the account is gone.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    redeemed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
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


class MessageKind(StrEnum):
    # "Would you want this?"
    ASKED = "asked"
    # For the business: enough people want it.
    READY = "ready"
    PUBLISHED = "published"


class MessageJob(db.Model):
    """Something that people should be told, saved with the change."""

    __tablename__ = "message_jobs"
    __table_args__ = (
        # Each of these happens once in the life of an offer.
        UniqueConstraint("offer_id", "kind", name="uq_message_jobs_offer"),
        CheckConstraint(
            one_of("kind", MessageKind), name="ck_message_jobs_kind"
        ),
        CheckConstraint(
            "done_at IS NULL OR failed_at IS NULL", name="ck_message_jobs_end"
        ),
        Index(
            "ix_message_jobs_waiting",
            "id",
            postgresql_where=text("done_at IS NULL AND failed_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    offer_id: Mapped[int] = mapped_column(
        ForeignKey("limited_offers.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    attempts: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0, server_default="0"
    )
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # The name of the last error, without its text.
    reason: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class OfferMessage(db.Model):
    """
    What one person was told about one offer. Only they see it.

    It points at the agreement of the person. When they turn messages
    off, the database deletes it, and it refuses one that comes later.
    """

    __tablename__ = "offer_messages"
    __table_args__ = (
        # Never the same message twice, whatever a worker does.
        UniqueConstraint(
            "user_id", "offer_id", "kind", name="uq_offer_messages_once"
        ),
        ForeignKeyConstraint(
            ["offer_id", "is_synthetic"],
            ["limited_offers.id", "limited_offers.is_synthetic"],
            name="fk_offer_messages_offer",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "is_synthetic"],
            ["users.id", "users.is_synthetic"],
            name="fk_offer_messages_user",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            one_of("kind", MessageKind), name="ck_offer_messages_kind"
        ),
        # Only a business is told without one, about its own offer.
        CheckConstraint(
            "CASE WHEN kind = 'ready' THEN agreement_id IS NULL "
            "ELSE agreement_id IS NOT NULL AND agreement_id = user_id END",
            name="ck_offer_messages_agreement",
        ),
        Index("ix_offer_messages_agreement", "agreement_id"),
        Index("ix_offer_messages_offer", "offer_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(nullable=False)
    agreement_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "message_agreements.user_id",
            name="fk_offer_messages_agreement",
            ondelete="CASCADE",
        )
    )
    offer_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
