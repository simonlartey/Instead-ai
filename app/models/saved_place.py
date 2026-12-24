from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class SavedPlace(db.Model):
    """A place someone saved to their account."""

    __tablename__ = "saved_places"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    # Google allows place IDs to be stored, but not place details.
    place_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )

    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
