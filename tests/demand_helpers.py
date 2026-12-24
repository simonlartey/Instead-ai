"""Make events directly, for tests that need many people."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy.dialects.postgresql import insert

from app.extensions import db
from app.models import DemandEvent, OutboxEntry, PersonCode


def code_of(person):
    return f"{person:064x}"


def add_demand(
    area,
    *people,
    event_type="need_requested",
    is_synthetic=False,
    occurred_at=None,
    sent=True,
    **values,
):
    """Save one event for each person, as Flask or Go would."""

    ids = []

    for person in people:
        db.session.execute(
            insert(PersonCode)
            .values(code=code_of(person))
            .on_conflict_do_nothing()
        )
        event = DemandEvent(
            id=uuid4(),
            community_id=area,
            is_synthetic=is_synthetic,
            person_code=code_of(person),
            occurred_at=occurred_at or datetime.now(timezone.utc),
            event_type=event_type,
            outcome=values.get("outcome"),
            schema_version=values.get("schema_version", 1),
            category=values.get("category", "meals"),
            time_window=values.get("time_window"),
            source="app",
            currency="USD",
            needs=[],
        )
        db.session.add(event)
        db.session.flush()
        db.session.add(
            OutboxEntry(
                event_id=event.id,
                sent_at=(
                    datetime.now(timezone.utc) - timedelta(hours=1)
                    if sent
                    else None
                ),
            )
        )
        ids.append(event.id)

    db.session.commit()

    return ids
