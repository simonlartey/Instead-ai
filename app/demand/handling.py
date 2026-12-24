"""What happens to one event after it is delivered."""

from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, cast
from uuid import UUID

from sqlalchemy import CursorResult, delete, exists, func, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.demand.models import FailedEvent, OutboxEntry, ProcessingReceipt
from app.demand.totals import EVENT_VERSIONS, cell_of, recount
from app.extensions import db


class Result(StrEnum):
    HANDLED = "handled"
    REPEATED = "repeated"
    # Cancelled, or the person stopped sharing. This is normal.
    GONE = "gone"


class UnknownVersionError(ValueError):
    """Raised for an event that this code does not understand."""


def handle_event(event_id: UUID, worker: str) -> Result:
    """Update the totals and save a receipt, in one transaction."""

    try:
        found = cell_of(event_id)

        if found is None:
            db.session.rollback()
            return Result.GONE

        version, cell = found

        if version not in EVENT_VERSIONS:
            raise UnknownVersionError

        # First, because it also keeps the event from being deleted
        # until the commit.
        is_new = db.session.scalar(
            insert(ProcessingReceipt)
            .values(event_id=event_id, worker=worker)
            .on_conflict_do_nothing()
            .returning(ProcessingReceipt.event_id)
        )

        if is_new is None:
            db.session.rollback()
            return Result.REPEATED

        recount([cell])
        db.session.execute(
            delete(FailedEvent).where(FailedEvent.event_id == event_id)
        )
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()

        if _is_about_a_deleted_event(error):
            return Result.GONE

        raise
    except Exception:
        db.session.rollback()
        raise

    return Result.HANDLED


def give_up(event_id: UUID, reason: str) -> None:
    """Put an event on the failed list, if it still exists."""

    values = {"reason": reason[:80], "failed_at": func.now()}

    try:
        db.session.execute(
            insert(FailedEvent)
            .values(event_id=event_id, **values)
            .on_conflict_do_update(
                index_elements=[FailedEvent.event_id], set_=values
            )
        )
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()

        if not _is_about_a_deleted_event(error):
            raise


def send_again(sent_before: datetime | timedelta) -> int:
    """
    Repair: send events again that were sent and never handled.

    Redis can lose what it was given. Give a moment, or an age that
    the database compares with its own clock.
    """

    limit = (
        func.now() - sent_before
        if isinstance(sent_before, timedelta)
        else sent_before
    )
    result = db.session.execute(
        update(OutboxEntry)
        .where(
            OutboxEntry.sent_at < limit,
            ~exists().where(
                ProcessingReceipt.event_id == OutboxEntry.event_id
            ),
            ~exists().where(FailedEvent.event_id == OutboxEntry.event_id),
        )
        .values(_WAITING),
        execution_options={"synchronize_session": False},
    )
    db.session.commit()

    return cast(CursorResult[Any], result).rowcount


def replay_failed() -> int:
    """Take every event off the failed list and send it again."""

    replayed = (
        delete(FailedEvent).returning(FailedEvent.event_id).cte("replayed")
    )
    result = db.session.execute(
        update(OutboxEntry)
        .where(OutboxEntry.event_id == replayed.c.event_id)
        .values(_WAITING),
        execution_options={"synchronize_session": False},
    )
    db.session.commit()

    return cast(CursorResult[Any], result).rowcount


_WAITING = {
    "sent_at": None,
    "leased_until": None,
    "attempts": 0,
    "next_attempt_at": func.now(),
}


def _is_about_a_deleted_event(error: IntegrityError) -> bool:
    diagnosis = getattr(error.orig, "diag", None)

    return (
        getattr(error.orig, "pgcode", None) == "23503"
        and diagnosis is not None
        and diagnosis.table_name
        in (ProcessingReceipt.__tablename__, FailedEvent.__tablename__)
    )
