import hashlib
import hmac
from collections.abc import Iterable
from datetime import datetime, timezone
from uuid import UUID

from flask import current_app
from sqlalchemy import delete, insert as plain_insert, select, update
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
from app.demand.totals import delete_events
from app.extensions import db


SCHEMA_VERSION = 1


def _keyed_digest(*parts: object) -> bytes:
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
    delete_events(DemandEvent.id == event_id)


def _lock_codes(consent_ids: Iterable[UUID]) -> list[str]:
    """Wait for events that are being saved, and allow no new ones."""

    codes = [person_code(consent_id) for consent_id in consent_ids]

    return list(
        db.session.scalars(
            select(PersonCode.code)
            .where(PersonCode.code.in_(codes))
            .order_by(PersonCode.code)
            .with_for_update()
        )
    )


def delete_events_of(consent_ids: Iterable[UUID]) -> None:
    """Delete everything that was shared under these consents."""

    codes = _lock_codes(consent_ids)
    delete_events(DemandEvent.person_code.in_(codes))
    db.session.execute(
        delete(PersonCode).where(PersonCode.code.in_(codes))
    )


def continue_events(
    consent_ids: Iterable[UUID], new_consent_id: UUID
) -> None:
    """
    Move the events of older agreements to a new one.

    With two codes, one person would count twice. The totals stay the
    same, because the new code has no events yet.
    """

    codes = _lock_codes(consent_ids)
    db.session.execute(
        update(DemandEvent)
        .where(DemandEvent.person_code.in_(codes))
        .values(person_code=allow_person_code(new_consent_id))
    )
    db.session.execute(
        delete(PersonCode).where(PersonCode.code.in_(codes))
    )
