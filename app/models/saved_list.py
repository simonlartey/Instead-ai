from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class SavedList(db.Model):
    """A named list of saved places that one person made."""

    __tablename__ = "saved_lists"
    __table_args__ = (
        # Lets the places in a list point at its owner as well.
        UniqueConstraint("id", "user_id", name="uq_saved_lists_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(40), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


# "Date night" and "date night" would be hard to tell apart.
Index(
    "uq_saved_lists_name",
    SavedList.user_id,
    func.lower(SavedList.name),
    unique=True,
)


class SavedListPlace(db.Model):
    """
    A saved place in a list.

    Both keys include the owner, so a list can only hold places that
    its owner saved. Removing a saved place takes it out of every list,
    and deleting a list leaves its places saved.
    """

    __tablename__ = "saved_list_places"
    __table_args__ = (
        ForeignKeyConstraint(
            ["list_id", "user_id"],
            ["saved_lists.id", "saved_lists.user_id"],
            name="fk_saved_list_places_list",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["user_id", "place_id"],
            ["saved_places.user_id", "saved_places.place_id"],
            name="fk_saved_list_places_place",
            ondelete="CASCADE",
        ),
        Index("ix_saved_list_places_place", "user_id", "place_id"),
    )

    list_id: Mapped[int] = mapped_column(primary_key=True)
    place_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(nullable=False)
