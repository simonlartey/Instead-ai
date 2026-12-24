from datetime import date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.demand.choices import BUDGET_LABELS, Category, TimeWindow
from app.demand.models import one_of
from app.extensions import db
from app.gaps.evidence import WeekPart
from app.gaps.supply import Cover


class Decision(StrEnum):
    # The catalog has something that fits, maybe not on all of the days
    # or not nearby. See the cover.
    MATCHED = "matched"
    # Every offer that is known does not fit.
    LIKELY_GAP = "likely_gap"
    # The catalog doesn't know enough, and most people found nothing.
    # That does not show that nobody offers it.
    SAID_NO = "said_no"
    SUPPLY_UNKNOWN = "supply_unknown"
    # Only sentences ask for it, it is "something else", or most people
    # find something that the catalog doesn't know.
    UNCLEAR = "unclear"


class GapDecision(db.Model):
    """
    What was decided about one need, and why.

    It holds no exact number of people, and nothing about a group that
    is too small. It can be made again as long as the events are there.
    """

    __tablename__ = "gap_decisions"
    __table_args__ = (
        CheckConstraint(
            one_of("category", Category), name="ck_gap_decisions_category"
        ),
        CheckConstraint(
            one_of("time_window", TimeWindow),
            name="ck_gap_decisions_time_window",
        ),
        CheckConstraint(
            one_of("week_part", WeekPart), name="ck_gap_decisions_week_part"
        ),
        CheckConstraint(
            f"max_price_cents IN ({', '.join(map(str, BUDGET_LABELS))})",
            name="ck_gap_decisions_price",
        ),
        CheckConstraint(
            one_of("decision", Decision), name="ck_gap_decisions_decision"
        ),
        CheckConstraint(
            one_of("cover", Cover), name="ck_gap_decisions_cover"
        ),
        # Missing data and sentences alone never make a gap.
        CheckConstraint(
            "decision <> 'likely_gap' "
            "OR (cover = 'none' AND asked_at_least > 0)",
            name="ck_gap_decisions_gap",
        ),
        CheckConstraint(
            "asked_at_least > 0 OR wrote_at_least > 0",
            name="ck_gap_decisions_people",
        ),
        Index(
            "uq_gap_decisions_need",
            "community_id",
            "day",
            "category",
            "time_window",
            "week_part",
            "max_price_cents",
            "needs",
            unique=True,
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id", ondelete="CASCADE"), nullable=False
    )
    # The last day that counts, in the time zone of the area.
    day: Mapped[date] = mapped_column(Date, nullable=False)

    category: Mapped[str] = mapped_column(String(20), nullable=False)
    time_window: Mapped[str | None] = mapped_column(String(20))
    week_part: Mapped[str] = mapped_column(String(20), nullable=False)
    max_price_cents: Mapped[int | None] = mapped_column(Integer)
    needs: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False
    )

    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    formula_version: Mapped[int] = mapped_column(
        SmallInteger, nullable=False
    )
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    # What the catalog says. Monday is 0.
    cover: Mapped[str] = mapped_column(String(20), nullable=False)
    covered_weekdays: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), nullable=False
    )
    unknown_weekdays: Mapped[list[int]] = mapped_column(
        ARRAY(SmallInteger), nullable=False
    )
    offers: Mapped[int] = mapped_column(Integer, nullable=False)
    # Those with a clear answer for each day.
    known_offers: Mapped[int] = mapped_column(Integer, nullable=False)
    # Each offer with its distance, and what is not met or not known.
    checked_offers: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False
    )

    # Different people, rounded down to a multiple of the smallest group.
    asked_at_least: Mapped[int] = mapped_column(Integer, nullable=False)
    wrote_at_least: Mapped[int] = mapped_column(Integer, nullable=False)
    searched_at_least: Mapped[int] = mapped_column(Integer, nullable=False)
    found_at_least: Mapped[int] = mapped_column(Integer, nullable=False)
    not_found_at_least: Mapped[int] = mapped_column(Integer, nullable=False)
