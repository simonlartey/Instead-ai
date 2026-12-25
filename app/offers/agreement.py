"""Whether somebody wants messages about offers. Nobody does at first."""

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.extensions import db
from app.offers.models import MessageAgreement


# Raise this when the text people agree to changes in meaning. Older
# agreements then stop counting until the person agrees again.
MESSAGES_VERSION = 1


def wants_messages(user_id: int) -> bool:
    return (
        db.session.scalar(
            select(MessageAgreement.user_id).where(
                MessageAgreement.user_id == user_id,
                MessageAgreement.version == MESSAGES_VERSION,
            )
        )
        is not None
    )


def set_messages(user_id: int, allowed: bool) -> None:
    """Agree to messages, or stop them. Safe to repeat."""

    if allowed:
        row = insert(MessageAgreement).values(
            user_id=user_id, version=MESSAGES_VERSION
        )
        db.session.execute(
            row.on_conflict_do_update(
                index_elements=[MessageAgreement.user_id],
                set_={"version": MESSAGES_VERSION, "agreed_at": func.now()},
                where=MessageAgreement.version != MESSAGES_VERSION,
            )
        )
    else:
        db.session.execute(
            delete(MessageAgreement).where(MessageAgreement.user_id == user_id)
        )

    db.session.commit()
