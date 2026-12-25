from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.demand.choices import Category, TimeWindow
from app.demand.models import one_of
from app.extensions import db
from app.needs.reading import Asks, Days
from app.needs.vector_type import Vector


class NeedReading(db.Model):
    """
    What was read from a sentence. It can be wrong.

    Only sentences of invented people exist, so this holds nothing
    about real ones. It is deleted together with the sentence.
    """

    __tablename__ = "need_readings"
    __table_args__ = (
        CheckConstraint(one_of("asks", Asks), name="ck_need_readings_asks"),
        CheckConstraint(
            one_of("category", Category), name="ck_need_readings_category"
        ),
        CheckConstraint(
            "(asks = 'something') = (category IS NOT NULL) "
            "AND (category IS NULL) = (category_sureness IS NULL)",
            name="ck_need_readings_has_category",
        ),
        CheckConstraint(
            one_of("time_window", TimeWindow),
            name="ck_need_readings_time_window",
        ),
        CheckConstraint(one_of("days", Days), name="ck_need_readings_days"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("need_phrases.event_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # A sentence is read again when this is not the current method.
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    asks: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str | None] = mapped_column(String(20))
    # Only for comparing readings of one method, not a probability.
    category_sureness: Mapped[float | None] = mapped_column(Double)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    time_window: Mapped[str | None] = mapped_column(String(20))
    days: Mapped[str | None] = mapped_column(String(20))
    needs: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False
    )
    # In the words of the sentence.
    excluded: Mapped[list[str]] = mapped_column(
        ARRAY(String(280)), nullable=False
    )
    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NeedVector(db.Model):
    """
    The meaning of a sentence as numbers of length 1 in total.

    The words can partly be guessed from it, so it is deleted together
    with the sentence too.
    """

    __tablename__ = "need_vectors"

    event_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("need_phrases.event_id", ondelete="CASCADE"),
        primary_key=True,
    )
    # Made again when this is not the current model.
    method: Mapped[str] = mapped_column(String(40), nullable=False)
    vector: Mapped[list[float]] = mapped_column(Vector(), nullable=False)
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NeedGroup(db.Model):
    """
    Sentences about the same thing. The ID stays the same between runs.

    The words are its name. They are empty as long as too few people
    wrote about it. A group is a detail and never shows a gap.
    """

    __tablename__ = "need_groups"
    __table_args__ = (
        ForeignKeyConstraint(
            ["community_id", "is_synthetic"],
            ["communities.id", "communities.is_synthetic"],
            name="fk_need_groups_community",
            ondelete="CASCADE",
        ),
        CheckConstraint("is_synthetic", name="ck_need_groups_invented"),
        CheckConstraint(
            one_of("category", Category), name="ck_need_groups_category"
        ),
        CheckConstraint(
            "people_at_least > 0 OR cardinality(words) = 0",
            name="ck_need_groups_words",
        ),
        Index("ix_need_groups_community", "community_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(Integer, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False, default=True)
    # Another method starts new groups.
    method: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    needs: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False
    )
    words: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), nullable=False, default=list
    )
    # Different people, rounded down to a multiple of the smallest group
    # of the area. 0 means too few to show.
    people_at_least: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class NeedGroupMember(db.Model):
    """The group of a sentence. It is deleted together with the vector."""

    __tablename__ = "need_group_members"

    event_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("need_vectors.event_id", ondelete="CASCADE"),
        primary_key=True,
    )
    group_id: Mapped[int] = mapped_column(
        ForeignKey("need_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
