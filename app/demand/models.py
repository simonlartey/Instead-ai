from collections.abc import Iterable
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.demand.choices import BUDGET_LABELS, Category, Need, TimeWindow
from app.extensions import db


class RequestStatus(StrEnum):
    OPEN = "open"
    CANCELLED = "cancelled"
    ENDED = "ended"


class EventType(StrEnum):
    NEED_REQUESTED = "need_requested"
    RESULT_FEEDBACK = "result_feedback"
    SEARCH_COMPLETED = "search_completed"


class EventSource(StrEnum):
    APP = "app"
    SIMULATOR = "simulator"


class Outcome(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"


class Signal(StrEnum):
    """What a total counts. These are never added together."""

    REQUESTED = "requested"
    NOT_FOUND = "not_found"
    # A finished search says what people look for, not what is missing.
    SEARCHED = "searched"


# In a total, for events that name no time.
ANY_TIME = "any"


def one_of(column: str, values: Iterable[str]) -> str:
    return f"{column} IN ({', '.join(repr(str(item)) for item in values)})"


def _wish_checks(table: str) -> tuple[CheckConstraint, ...]:
    """Let the database refuse anything that is not a fixed value."""

    needs = ", ".join(repr(str(need)) for need in Need)
    budgets = ", ".join(str(budget) for budget in BUDGET_LABELS)

    return (
        CheckConstraint(
            one_of("category", Category), name=f"ck_{table}_category"
        ),
        CheckConstraint(
            one_of("time_window", TimeWindow),
            name=f"ck_{table}_time_window",
        ),
        CheckConstraint(
            f"budget_cents IN ({budgets})", name=f"ck_{table}_budget"
        ),
        CheckConstraint(
            f"needs <@ ARRAY[{needs}]::varchar[]", name=f"ck_{table}_needs"
        ),
    )


class _Wish:
    """What someone wants, in fixed values only."""

    category: Mapped[str] = mapped_column(String(20), nullable=False)
    # The most they would pay, in cents. Empty means no preference.
    budget_cents: Mapped[int | None] = mapped_column(Integer)
    time_window: Mapped[str | None] = mapped_column(String(20))
    needs: Mapped[list[str]] = mapped_column(
        ARRAY(String(20)),
        nullable=False,
        default=list,
    )


class Community(db.Model):
    """An area whose demand is counted together."""

    __tablename__ = "communities"
    __table_args__ = (
        # Lets an event point at both.
        UniqueConstraint("id", "is_synthetic", name="uq_communities_kind"),
        CheckConstraint(
            "minimum_group_size >= "
            "CASE WHEN is_synthetic THEN 5 ELSE 11 END",
            name="ck_communities_group_size",
        ),
        CheckConstraint(
            "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180",
            name="ck_communities_center",
        ),
        CheckConstraint(
            "radius_km > 0 AND radius_km <= 100",
            name="ck_communities_radius",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    latitude: Mapped[float] = mapped_column(Double, nullable=False)
    longitude: Mapped[float] = mapped_column(Double, nullable=False)
    radius_km: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False)
    # Totals about fewer people than this are never shown.
    minimum_group_size: Mapped[int] = mapped_column(
        SmallInteger, nullable=False
    )
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    # The events of earlier days are deleted, so those totals are final.
    counted_from: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class ConsentRecord(db.Model):
    """When someone agreed to share demand, and when they stopped."""

    __tablename__ = "consent_records"
    __table_args__ = (
        Index(
            "uq_consent_records_active",
            "user_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
        ),
        Index("ix_consent_records_user_id", "user_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    withdrawn_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class ConsumerRequest(_Wish, db.Model):
    """Something a person asked for. Only they can see it."""

    __tablename__ = "consumer_requests"
    __table_args__ = (
        *_wish_checks("consumer_requests"),
        CheckConstraint(
            one_of("status", RequestStatus),
            name="ck_consumer_requests_status",
        ),
        # Asking twice for the same thing is one request.
        Index(
            "uq_consumer_requests_open",
            "user_id",
            "community_id",
            "category",
            "budget_cents",
            "time_window",
            "needs",
            unique=True,
            postgresql_where=text("status = 'open'"),
            postgresql_nulls_not_distinct=True,
        ),
        Index("ix_consumer_requests_user", "user_id", "created_at"),
        Index("ix_consumer_requests_created_at", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=RequestStatus.OPEN
    )
    # Whether an event was made, so the person can see what counts.
    is_shared: Mapped[bool] = mapped_column(nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    community: Mapped[Community] = relationship(lazy="joined")


class PersonCode(db.Model):
    """
    A code that events may use now.

    It is deleted when the person stops sharing, and the database then
    deletes its events. An event that arrives later has no code to
    point at, so it can't be saved.
    """

    __tablename__ = "demand_person_codes"

    code: Mapped[str] = mapped_column(String(64), primary_key=True)


class DemandEvent(_Wish, db.Model):
    """
    A sign of demand, with the person taken out.

    It has no link to an account or a request. The person code can be
    traced back only with the secret key. See app/demand/events.py.
    """

    __tablename__ = "demand_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["community_id", "is_synthetic"],
            ["communities.id", "communities.is_synthetic"],
            name="fk_demand_events_community",
        ),
        # Lets a sentence point at both.
        UniqueConstraint("id", "is_synthetic", name="uq_demand_events_kind"),
        *_wish_checks("demand_events"),
        CheckConstraint(
            one_of("event_type", EventType),
            name="ck_demand_events_type",
        ),
        CheckConstraint(
            "(event_type = 'result_feedback') = (outcome IS NOT NULL) "
            f"AND {one_of('outcome', Outcome)}",
            name="ck_demand_events_outcome",
        ),
        CheckConstraint(
            one_of("source", EventSource), name="ck_demand_events_source"
        ),
        CheckConstraint(
            "source <> 'simulator' OR is_synthetic",
            name="ck_demand_events_simulator",
        ),
        CheckConstraint(
            "currency = 'USD'", name="ck_demand_events_currency"
        ),
        Index(
            "ix_demand_events_community", "community_id", "occurred_at"
        ),
        Index("ix_demand_events_person_code", "person_code"),
        Index("ix_demand_events_occurred_at", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    schema_version: Mapped[int] = mapped_column(
        SmallInteger, nullable=False
    )
    event_type: Mapped[str] = mapped_column(String(30), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    community_id: Mapped[int] = mapped_column(nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False)
    person_code: Mapped[str] = mapped_column(
        ForeignKey(
            "demand_person_codes.code",
            name="fk_demand_events_person_code",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(20))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class NeedPhrase(db.Model):
    """
    What an invented person wrote. Real people only choose from lists.

    The database refuses a sentence for a real area, and deletes it
    together with its event.
    """

    __tablename__ = "need_phrases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["event_id", "is_synthetic"],
            ["demand_events.id", "demand_events.is_synthetic"],
            name="fk_need_phrases_event",
            ondelete="CASCADE",
        ),
        CheckConstraint("is_synthetic", name="ck_need_phrases_invented"),
        CheckConstraint("btrim(text) <> ''", name="ck_need_phrases_text"),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    is_synthetic: Mapped[bool] = mapped_column(nullable=False, default=True)
    text: Mapped[str] = mapped_column(String(280), nullable=False)


class OutboxEntry(db.Model):
    """An event that still has to be sent to the workers."""

    __tablename__ = "event_outbox"
    __table_args__ = (
        Index(
            "ix_event_outbox_waiting",
            "next_attempt_at",
            postgresql_where=text("sent_at IS NULL"),
        ),
    )

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("demand_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    attempts: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("0")
    )
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    # Set while a relay is sending the event.
    leased_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class ProcessingReceipt(db.Model):
    """
    Proof that an event was handled.

    It is saved together with the result, so an event that arrives
    again has no effect.
    """

    __tablename__ = "processing_receipts"

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("demand_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    worker: Mapped[str] = mapped_column(String(64), nullable=False)
    handled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class FailedEvent(db.Model):
    """An event that was given up, until someone replays it."""

    __tablename__ = "failed_events"

    event_id: Mapped[UUID] = mapped_column(
        ForeignKey("demand_events.id", ondelete="CASCADE"),
        primary_key=True,
    )
    # A fixed word or the name of an error, never its message, because
    # that can repeat values.
    reason: Mapped[str] = mapped_column(String(80), nullable=False)
    failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class DemandTotal(db.Model):
    """
    How many different people gave one signal on one day.

    This holds exact counts, also small ones. Only app/demand/report.py
    and app/demand/trends.py may show them. See app/demand/totals.py.
    """

    __tablename__ = "demand_aggregates"
    __table_args__ = (
        CheckConstraint(
            one_of("category", Category),
            name="ck_demand_aggregates_category",
        ),
        CheckConstraint(
            one_of("time_window", (*TimeWindow, ANY_TIME)),
            name="ck_demand_aggregates_time_window",
        ),
        CheckConstraint(
            one_of("signal", Signal), name="ck_demand_aggregates_signal"
        ),
        CheckConstraint("people > 0", name="ck_demand_aggregates_people"),
    )

    community_id: Mapped[int] = mapped_column(
        ForeignKey("communities.id"), primary_key=True
    )
    # In the time zone of the area.
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    category: Mapped[str] = mapped_column(String(20), primary_key=True)
    time_window: Mapped[str] = mapped_column(String(20), primary_key=True)
    signal: Mapped[str] = mapped_column(String(20), primary_key=True)
    people: Mapped[int] = mapped_column(Integer, nullable=False)
    # Which rules made this number. Old totals can't be made again.
    formula_version: Mapped[int] = mapped_column(
        SmallInteger, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
