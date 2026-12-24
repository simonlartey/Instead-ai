from datetime import datetime, timezone

from sqlalchemy import select, update

from app.demand.events import (
    allow_person_code,
    continue_events,
    delete_events_of,
)
from app.demand.models import ConsentRecord, ConsumerRequest
from app.extensions import db
from app.models.user import User


# Raise this when the text people agree to changes in meaning. Older
# agreements then stop counting until the person agrees again.
#
# 1: requests, and answers to "Did you find what you need?"
# 2: also finished searches
CONSENT_VERSION = 2


def lock_user(user_id: int) -> None:
    """Make simultaneous changes by one person wait for each other."""

    db.session.get(User, user_id, with_for_update=True)


def find_consent(user_id: int) -> ConsentRecord | None:
    """Return the agreement that counts now, if there is one."""

    return db.session.scalar(
        select(ConsentRecord).where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.version == CONSENT_VERSION,
            ConsentRecord.withdrawn_at.is_(None),
        )
    )


def set_consent(user_id: int, granted: bool) -> ConsentRecord | None:
    """Agree to share demand, or stop and delete what was shared."""

    lock_user(user_id)
    consent = find_consent(user_id)

    if granted and consent is not None:
        db.session.commit()

        return consent

    now = datetime.now(timezone.utc)
    older = db.session.scalars(
        update(ConsentRecord)
        .where(
            ConsentRecord.user_id == user_id,
            ConsentRecord.withdrawn_at.is_(None),
        )
        .values(withdrawn_at=now)
        .returning(ConsentRecord.id)
    ).all()

    if granted:
        # A new record gives the person a new code.
        consent = ConsentRecord(
            user_id=user_id,
            version=CONSENT_VERSION,
            granted_at=now,
        )
        db.session.add(consent)
        db.session.flush()
        allow_person_code(consent.id)
        # Only an agreement to an older text can still be active here.
        continue_events(older, consent.id)
    else:
        consent = None
        delete_events_of(
            db.session.scalars(
                select(ConsentRecord.id).where(
                    ConsentRecord.user_id == user_id
                )
            )
        )
        db.session.execute(
            update(ConsumerRequest)
            .where(ConsumerRequest.user_id == user_id)
            .values(is_shared=False)
        )

    db.session.commit()

    return consent
