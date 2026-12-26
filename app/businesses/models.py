from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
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


class WorkspaceChoice(db.Model):
    """
    The workspace that a person used last, and the business in it.

    The key to the member means that nobody can have a business here that
    is not theirs. It goes when they leave the business.
    """

    __tablename__ = "workspace_choices"
    __table_args__ = (
        ForeignKeyConstraint(
            ["business_id", "user_id"],
            ["business_members.business_id", "business_members.user_id"],
            name="fk_workspace_choices_member",
            ondelete="CASCADE",
        ),
        Index("ix_workspace_choices_member", "business_id", "user_id"),
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
        autoincrement=False,
    )
    is_personal: Mapped[bool] = mapped_column(Boolean)
    # It stays while the person is in the personal workspace, so that the
    # way back leads to the same business.
    business_id: Mapped[int | None] = mapped_column(Integer)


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


class RequestState(StrEnum):
    WAITING = "waiting"
    # The admin has the code and gives it to somebody at the business.
    CHECKING = "checking"
    # The person entered the code, so they can be reached there.
    CONFIRMED = "confirmed"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


OPEN_STATES = (
    RequestState.WAITING,
    RequestState.CHECKING,
    RequestState.CONFIRMED,
)


class CheckMethod(StrEnum):
    """How the admin reached the business. The person never chooses it."""

    PHONE = "phone"
    VISIT = "visit"
    LETTER = "letter"


class BusinessRequest(db.Model):
    """
    A person who says that a business is theirs.

    It gives no rights. Only its approval adds a member. The database
    refuses an approval without a confirmed code, and a person who
    decides about their own request.
    """

    __tablename__ = "business_requests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "is_synthetic"],
            ["users.id", "users.is_synthetic"],
            name="fk_business_requests_user",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["community_id", "is_synthetic"],
            ["communities.id", "communities.is_synthetic"],
            name="fk_business_requests_community",
        ),
        ForeignKeyConstraint(
            ["business_id", "is_synthetic"],
            ["businesses.id", "businesses.is_synthetic"],
            name="fk_business_requests_business",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            one_of("state", RequestState), name="ck_business_requests_state"
        ),
        CheckConstraint(
            one_of("method", CheckMethod), name="ck_business_requests_method"
        ),
        # A new one has an address, and any other a business.
        CheckConstraint(
            "CASE WHEN is_new THEN address IS NOT NULL "
            "ELSE business_id IS NOT NULL END",
            name="ck_business_requests_kind",
        ),
        CheckConstraint(
            "(state = 'checking') = (code_hash IS NOT NULL) "
            "AND (code_hash IS NULL) = (code_expires_at IS NULL)",
            name="ck_business_requests_code",
        ),
        CheckConstraint(
            "state NOT IN ('confirmed', 'approved') "
            "OR confirmed_at IS NOT NULL",
            name="ck_business_requests_confirmed",
        ),
        CheckConstraint(
            "state <> 'approved' OR business_id IS NOT NULL",
            name="ck_business_requests_approved",
        ),
        CheckConstraint(
            "reviewer_id <> user_id", name="ck_business_requests_reviewer"
        ),
        CheckConstraint(
            "(state IN ('approved', 'rejected', 'withdrawn')) "
            "= (closed_at IS NOT NULL)",
            name="ck_business_requests_closed",
        ),
        # Sending the same request twice by mistake is one request.
        UniqueConstraint(
            "user_id", "request_id", name="uq_business_requests_request"
        ),
        Index(
            "uq_business_requests_open",
            "user_id",
            "business_id",
            unique=True,
            postgresql_where=text(
                "state IN ('waiting', 'checking', 'confirmed')"
            ),
        ),
        Index("ix_business_requests_state", "state", "id"),
        Index("ix_business_requests_business", "business_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    community_id: Mapped[int] = mapped_column(nullable=False)
    is_new: Mapped[bool] = mapped_column(nullable=False)
    # Empty for a new one, until it is approved.
    business_id: Mapped[int | None] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(String(500))
    request_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    state: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RequestState.WAITING
    )
    # Goes up with each change, so that nobody decides about an old page.
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    method: Mapped[str | None] = mapped_column(String(20))
    code_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    code_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    tries_left: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, default=0
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # Empty if the account is gone.
    reviewer_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # Why it was rejected. The person reads it.
    reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
