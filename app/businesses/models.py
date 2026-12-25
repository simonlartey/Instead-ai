from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.businesses.permissions import Role
from app.demand.models import one_of
from app.extensions import db


class BusinessMember(db.Model):
    """
    One person in one business. The row is the only source of the role.

    The database refuses an invented person in a real business, so demo
    sign-in can never open one.
    """

    __tablename__ = "business_members"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "is_synthetic"],
            ["businesses.id", "businesses.is_synthetic"],
            name="fk_business_members_business",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "is_synthetic"],
            ["users.id", "users.is_synthetic"],
            name="fk_business_members_user",
            ondelete="CASCADE",
        ),
        CheckConstraint(one_of("role", Role), name="ck_business_members_role"),
        Index("ix_business_members_user", "user_id"),
    )

    business_id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(primary_key=True)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ChangeAction(StrEnum):
    OFFER_ADDED = "offer_added"
    OFFER_CHANGED = "offer_changed"
    OFFER_DELETED = "offer_deleted"
    HOURS_CHANGED = "hours_changed"
    MEMBER_ADDED = "member_added"
    MEMBER_CHANGED = "member_changed"
    MEMBER_REMOVED = "member_removed"
    LIMITED_OFFER_ADDED = "limited_offer_added"
    LIMITED_OFFER_CHANGED = "limited_offer_changed"
    LIMITED_OFFER_STEP = "limited_offer_step"


class BusinessChange(db.Model):
    """
    Who changed what in a business. Rows are only ever added.

    It is saved together with the change, so there is never one without
    the other. It holds facts about the business, none about customers.
    """

    __tablename__ = "business_changes"
    __table_args__ = (
        CheckConstraint(
            one_of("action", ChangeAction), name="ck_business_changes_action"
        ),
        # Adding the same thing twice by mistake is one change.
        Index(
            "uq_business_changes_request",
            "business_id",
            "request_id",
            unique=True,
            postgresql_where=text("request_id IS NOT NULL"),
        ),
        Index("ix_business_changes_business", "business_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(
        ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False
    )
    # Empty if the account is gone.
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(30), nullable=False)
    # The offer, location or person. It can be deleted, so it is no key.
    subject_id: Mapped[int] = mapped_column(Integer, nullable=False)
    request_id: Mapped[UUID | None] = mapped_column(Uuid)
    before: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    after: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True)
    )
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
