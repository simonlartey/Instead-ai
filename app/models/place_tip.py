from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import DateTime
from sqlalchemy import Enum as SqlEnum
from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class TipStatus(str, Enum):
    """Moderation status for a student's tip."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    REMOVED = "removed"


class PlaceTip(db.Model):
    """A short tip about a place, written by a student."""

    __tablename__ = "place_tips"

    id: Mapped[int] = mapped_column(primary_key=True)

    place_id: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # Sent by the author to help the reviewer. Never shown as fact.
    place_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )

    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    text: Mapped[str] = mapped_column(
        String(280),
        nullable=False,
    )

    status: Mapped[TipStatus] = mapped_column(
        SqlEnum(
            TipStatus,
            name="tip_status",
            native_enum=False,
            values_callable=lambda enum: [
                item.value for item in enum
            ],
        ),
        nullable=False,
        default=TipStatus.PENDING,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"<PlaceTip id={self.id} "
            f"status={self.status.value!r}>"
        )


Index(
    "ix_place_tips_place_id_status",
    PlaceTip.place_id,
    PlaceTip.status,
)

# One pending or approved tip per person per place, even when two
# requests arrive at once.
_is_open = PlaceTip.status.in_(
    (TipStatus.PENDING, TipStatus.APPROVED)
)

Index(
    "uq_place_tips_open_author_place",
    PlaceTip.author_id,
    PlaceTip.place_id,
    unique=True,
    sqlite_where=_is_open,
    postgresql_where=_is_open,
)
