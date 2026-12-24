from datetime import date
from enum import Enum
from uuid import UUID, uuid4

from sqlalchemy import Date
from sqlalchemy import Enum as SqlEnum
from sqlalchemy import ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class UsageAction(str, Enum):
    """Actions counted to learn whether Instead is useful."""

    SEARCH = "search"
    SEARCH_WITHOUT_MATCH = "search_without_match"
    FOLLOW_UP = "follow_up"
    PLACE_OPEN = "place_open"
    PLACE_SAVE = "place_save"
    DIRECTIONS = "directions"
    WEBSITE = "website"
    CALL = "call"


def _action_column(**options) -> Mapped[UsageAction]:
    return mapped_column(
        SqlEnum(
            UsageAction,
            name="usage_action",
            native_enum=False,
            values_callable=lambda enum: [
                item.value for item in enum
            ],
        ),
        **options,
    )


class DailyUsage(db.Model):
    """How often one account did something on one day."""

    __tablename__ = "daily_usage"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    day: Mapped[date] = mapped_column(
        Date,
        primary_key=True,
        index=True,
    )
    action: Mapped[UsageAction] = _action_column(primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class WeeklyPlaceUsage(db.Model):
    """
    How often a place was acted on in one week, by anyone.

    There is no account here, because the places someone opens can be
    as personal as what they search for.
    """

    __tablename__ = "weekly_place_usage"

    # Google allows place IDs to be stored, but not place details.
    place_id: Mapped[str] = mapped_column(
        String(255),
        primary_key=True,
    )
    week: Mapped[date] = mapped_column(
        Date,
        primary_key=True,
        index=True,
    )
    action: Mapped[UsageAction] = _action_column(primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False)


class SearchSample(db.Model):
    """
    Search text from someone who chose to share it.

    It has no account, session or location. The random ID and the
    week-only date avoid revealing the order searches were made in.
    """

    __tablename__ = "search_samples"

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )
    week: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(String(200), nullable=False)
    is_follow_up: Mapped[bool] = mapped_column(nullable=False)
