import hashlib
import hmac
from collections.abc import Iterable
from datetime import datetime, timezone
from uuid import UUID

from flask import current_app
from sqlalchemy import delete, insert as plain_insert
from sqlalchemy.dialects.postgresql import insert

from app.demand.choices import CURRENCY
from app.demand.models import (
    Community,
    ConsentRecord,
    DemandEvent,
    EventSource,
    EventType,
    OutboxEntry,
    Outcome,
    PersonCode,
)
from app.extensions import db


SCHEMA_VERSION = 1


def _keyed_digest(*parts) -> bytes:
    key = current_app.config["DEMAND_CODE_KEY"].encode()
    message = ":".join(str(part) for part in parts).encode()

    return hmac.digest(key, message, hashlib.sha256)


def person_code(consent_id: UUID) -> str:
    """Return the code for one person during one consent."""

    return _keyed_digest("person", consent_id).hex()


def allow_person_code(consent_id: UUID) -> str:
    """
    Let events use the code of this consent, and return it.

    Call this only while the person's row is locked, so that it can't
    undo a withdrawal.
    """

    code = person_code(consent_id)
    db.session.execute(
        insert(PersonCode).values(code=code).on_conflict_do_nothing()
    )

    return code


def request_event_id(request_id: UUID) -> UUID:
    """
    Return the event ID of a request.

    It can be worked out again to delete the event, but the event
    itself does not reveal the request.
    """

    return UUID(bytes=_keyed_digest("request", request_id)[:16])


def feedback_event_id(user_id: int, session_id: str) -> UUID:
    return UUID(bytes=_keyed_digest("feedback", user_id, session_id)[:16])


def add_event(
    event_id: UUID,
    event_type: EventType,
    *,
    consent: ConsentRecord,
    community: Community,
    wish: dict,
    outcome: Outcome | None = None,
) -> bool:
    """
    Add an event and its outbox entry to the current transaction.

    Return False if this event was already added.
    """

    added = db.session.scalar(
        insert(DemandEvent)
        .values(
            id=event_id,
            schema_version=SCHEMA_VERSION,
            event_type=event_type,
            source=EventSource.APP,
            community_id=community.id,
            is_synthetic=community.is_synthetic,
            person_code=allow_person_code(consent.id),
            currency=CURRENCY,
            outcome=outcome,
            occurred_at=datetime.now(timezone.utc),
            **wish,
        )
        .on_conflict_do_nothing(index_elements=[DemandEvent.id])
        .returning(DemandEvent.id)
    )

    if added is None:
        return False

    db.session.execute(plain_insert(OutboxEntry).values(event_id=event_id))

    return True


def delete_event(event_id: UUID) -> None:
    db.session.execute(
        delete(DemandEvent).where(DemandEvent.id == event_id)
    )


def delete_events_of(consent_ids: Iterable[UUID]) -> None:
    """
    Delete everything that was shared under these consents.

    The database deletes the events with their codes. It also waits
    for an event that is being saved at this moment.
    """

    codes = [person_code(consent_id) for consent_id in consent_ids]
    db.session.execute(
        delete(PersonCode).where(PersonCode.code.in_(codes))
    )
