from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.demand.models import one_of
from app.demand.trends import Direction
from app.extensions import db
from app.gaps.models import Decision, GapDecision
from app.gaps.supply import Cover
from app.opportunities.scoring import Kind, Sureness, find_kind


class Opportunity(db.Model):
    """
    How important one missing thing is, with each part of the score.

    What is missing, for whom and why is in the decision. An opportunity
    goes together with it.
    """

    __tablename__ = "opportunities"
    __table_args__ = (
        *(
            CheckConstraint(
                f"{name} BETWEEN 0 AND 100", name=f"ck_opportunities_{name}"
            )
            for name in ("score", "demand", "unmet", "trend")
        ),
        CheckConstraint(
            one_of("direction", Direction), name="ck_opportunities_direction"
        ),
        CheckConstraint(
            one_of("sureness", Sureness), name="ck_opportunities_sureness"
        ),
        CheckConstraint(
            "sureness = 'low' OR cardinality(doubts) < 2",
            name="ck_opportunities_doubts",
        ),
    )

    decision_id: Mapped[int] = mapped_column(
        ForeignKey("gap_decisions.id", ondelete="CASCADE"), primary_key=True
    )
    decision: Mapped[GapDecision] = relationship()
    # The same for this need in this area on every day.
    need_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)

    score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    score_version: Mapped[int] = mapped_column(SmallInteger, nullable=False)

    # The parts, from 0 to 100. Empty if not known.
    demand: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    unmet: Mapped[int | None] = mapped_column(SmallInteger)
    trend: Mapped[int | None] = mapped_column(SmallInteger)

    # The trend of the whole category in the area.
    direction: Mapped[str] = mapped_column(String(20), nullable=False)
    change_percent: Mapped[int | None] = mapped_column(Integer)

    sureness: Mapped[str] = mapped_column(String(20), nullable=False)
    doubts: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)), nullable=False
    )
    made_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    @property
    def kind(self) -> Kind | None:
        return kind_of(self.decision)


def kind_of(decision: GapDecision) -> Kind | None:
    return find_kind(
        Decision(decision.decision),
        Cover(decision.cover),
        found=decision.found_at_least,
        not_found=decision.not_found_at_least,
    )
