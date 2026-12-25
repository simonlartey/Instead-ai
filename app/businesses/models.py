from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    func,
)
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
