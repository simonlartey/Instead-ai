"""Creates and reads the messages about offers, inside the app only."""

from datetime import datetime, timedelta, timezone
from typing import Any, NamedTuple, cast

from sqlalchemy import (
    CursorResult,
    Select,
    delete,
    func,
    literal,
    null,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError

from app.businesses.models import BusinessMember
from app.businesses.permissions import Permission, Role, list_permissions
from app.catalog.models import Business, BusinessStatus
from app.extensions import db
from app.offers.agreement import MESSAGES_VERSION
from app.offers.interest import asked_for_it, said_yes
from app.offers.models import (
    LimitedOffer,
    MessageAgreement,
    MessageJob,
    MessageKind,
    OfferMessage,
    OfferState,
)
from app.outages import is_outage


MAX_TRIES = 5
MESSAGE_RETENTION = timedelta(days=180)
JOB_RETENTION = timedelta(days=30)
# Nobody reads more of them at once.
LONGEST_LIST = 50

# A message is made, and shown, only while it is still true.
_TRUE_IN = {
    MessageKind.ASKED: (OfferState.COLLECTING, OfferState.READY),
    MessageKind.READY: (OfferState.READY,),
    MessageKind.PUBLISHED: (OfferState.PUBLISHED,),
}
_MAY_PUBLISH = [
    role
    for role in Role
    if Permission.MANAGE_OFFERS in list_permissions(role)
]


class Delivery(NamedTuple):
    kind: str
    # None if it failed, and is tried again or given up.
    messages: int | None


class ShownMessage(NamedTuple):
    message: OfferMessage
    offer: LimitedOffer
    business: Business


def deliver_next() -> Delivery | None:
    """
    Do the oldest job that waits. Return None if there is none.

    The messages and the note that the job is done are one transaction.
    If this stops in the middle, nothing happened and the job waits
    again. Two workers never have the same job at the same time.
    """

    job = db.session.scalar(
        select(MessageJob)
        .where(
            MessageJob.done_at.is_(None),
            MessageJob.failed_at.is_(None),
            MessageJob.next_attempt_at <= func.now(),
        )
        .order_by(MessageJob.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )

    if job is None:
        db.session.rollback()
        return None

    job_id, kind = job.id, job.kind

    try:
        count = _create_messages(job.offer_id, MessageKind(kind))
        job.done_at = datetime.now(timezone.utc)
        db.session.commit()
    except Exception as error:
        db.session.rollback()

        if isinstance(error, DBAPIError) and is_outage(error):
            raise

        _try_later(job_id, type(error).__name__)

        return Delivery(kind, None)

    return Delivery(kind, count)


def retry_failed() -> int:
    """Give jobs that were given up another chance."""

    result = db.session.execute(
        update(MessageJob)
        .where(MessageJob.failed_at.is_not(None))
        .values(failed_at=None, attempts=0, next_attempt_at=func.now())
    )
    db.session.commit()

    return cast(CursorResult[Any], result).rowcount


def list_messages(
    user_id: int, now: datetime | None = None
) -> list[ShownMessage]:
    """Return what is still true, the newest first."""

    now = now or datetime.now(timezone.utc)
    rows = db.session.execute(
        select(OfferMessage, LimitedOffer, Business)
        .join(LimitedOffer, LimitedOffer.id == OfferMessage.offer_id)
        .join(Business, Business.id == LimitedOffer.business_id)
        .where(
            OfferMessage.user_id == user_id,
            Business.status == BusinessStatus.ACTIVE,
            # Somebody who left a business hears nothing more about it.
            or_(
                OfferMessage.kind != MessageKind.READY,
                select(BusinessMember.user_id)
                .where(
                    BusinessMember.business_id == Business.id,
                    BusinessMember.user_id == user_id,
                    BusinessMember.role.in_(_MAY_PUBLISH),
                )
                .exists(),
            ),
        )
        .order_by(OfferMessage.id.desc())
    )
    shown = [
        ShownMessage(*row)
        for row in rows
        if row[1].state_at(now) in _TRUE_IN[MessageKind(row[0].kind)]
    ]

    return shown[:LONGEST_LIST]


def mark_read(user_id: int, up_to: int) -> None:
    """Up to the newest one that was shown, as a newer one was not seen."""

    db.session.execute(
        update(OfferMessage)
        .where(
            OfferMessage.user_id == user_id,
            OfferMessage.id <= up_to,
            OfferMessage.read_at.is_(None),
        )
        .values(read_at=func.now())
    )
    db.session.commit()


def delete_old_messages(now: datetime | None = None) -> None:
    now = now or datetime.now(timezone.utc)
    db.session.execute(
        delete(OfferMessage).where(
            OfferMessage.created_at <= now - MESSAGE_RETENTION
        )
    )
    db.session.execute(
        delete(MessageJob).where(MessageJob.done_at <= now - JOB_RETENTION)
    )
    db.session.commit()


def _create_messages(offer_id: int, kind: MessageKind) -> int:
    now = datetime.now(timezone.utc)
    offer = db.session.get_one(LimitedOffer, offer_id)

    if offer.state_at(now) not in _TRUE_IN[kind]:
        # It went on or ended before the job was done.
        return 0

    people = (
        _find_team(offer)
        if kind == MessageKind.READY
        else _find_people(offer, kind, now)
    )
    result = db.session.execute(
        insert(OfferMessage)
        .from_select(
            ["user_id", "agreement_id", "offer_id", "is_synthetic", "kind"],
            people.add_columns(
                literal(offer.id), literal(offer.is_synthetic), literal(kind)
            ),
        )
        .on_conflict_do_nothing()
    )

    return cast(CursorResult[Any], result).rowcount


def _find_people(
    offer: LimitedOffer, kind: MessageKind, now: datetime
) -> Select[Any]:
    """
    Return who agreed to messages, and asked for this or said yes.

    Each row will point at the agreement. If somebody turns messages off
    at this moment, the database refuses the rows and the job starts
    again, or it deletes the message that was just made.
    """

    person = MessageAgreement.user_id
    wants_it = asked_for_it(person, now)

    if kind == MessageKind.PUBLISHED:
        wants_it = or_(wants_it, said_yes(person))

    return (
        select(person, person.label("agreement"))
        .join(LimitedOffer, LimitedOffer.id == offer.id)
        .join(Business, Business.id == LimitedOffer.business_id)
        .where(MessageAgreement.version == MESSAGES_VERSION, wants_it)
    )


def _find_team(offer: LimitedOffer) -> Select[Any]:
    """They set the goal, so this needs no other agreement."""

    return select(BusinessMember.user_id, null().label("agreement")).where(
        BusinessMember.business_id == offer.business_id,
        BusinessMember.role.in_(_MAY_PUBLISH),
    )


def _try_later(job_id: int, reason: str) -> None:
    job = db.session.get_one(MessageJob, job_id, with_for_update=True)
    job.attempts += 1
    job.reason = reason[:80]

    if job.attempts >= MAX_TRIES:
        job.failed_at = datetime.now(timezone.utc)
    else:
        job.next_attempt_at = datetime.now(timezone.utc) + timedelta(
            seconds=2**job.attempts
        )

    db.session.commit()
