"""Deletes an account with everything that belongs to it, for good.

Late work can't bring anything back, because the database refuses rows
about an account or a person code that is gone. A backup could. So each
deletion is written down in PostgreSQL and in Redis, and done again when
an older backup is restored. See docs/adr/0027-delete-account.md.
"""

import json
import logging
from collections.abc import Iterable
from datetime import datetime, timezone
from uuid import uuid4

from flask import current_app
from redis import Redis, RedisError
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.businesses.changes import lock_business
from app.businesses.models import (
    BusinessChange,
    BusinessMember,
    ChangeAction,
)
from app.businesses.permissions import Role
from app.catalog.models import Business
from app.demand.consent import lock_user
from app.demand.events import delete_events_of
from app.demand.models import ConsentRecord
from app.extensions import db
from app.models.account_deletion import AccountDeletion
from app.models.user import User
from app.offers.models import ClaimState, OfferClaim


logger = logging.getLogger(__name__)

# Redis keeps its data apart from PostgreSQL, so a restore of one of them
# leaves the other as it was.
DELETIONS = "instead:deleted-accounts"


class AccountDeletionError(ValueError):
    """Raised if this account can't be deleted now."""


def delete_account(user_id: int) -> None:
    """
    Delete this account and everything about the person.

    All of it is one transaction, so it can't stop halfway.
    """

    # First, as each change of a team locks its business before a person.
    for business in db.session.scalars(
        select(Business)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(BusinessMember.user_id == user_id)
        .order_by(Business.id)
    ).all():
        lock_business(business)

    lock_user(user_id)
    user = db.session.get(User, user_id, populate_existing=True)

    if user is None:
        # Another request did it.
        db.session.rollback()
        return

    if user.is_synthetic:
        db.session.rollback()
        raise AccountDeletionError("Demo accounts can’t be deleted.")

    if name := _find_business_without_other_owner(user_id):
        db.session.rollback()
        raise AccountDeletionError(
            f"You are the only owner of {name}. Make somebody else an "
            "owner first, or write to us to close the business."
        )

    _erase(user)
    db.session.commit()
    _forget_chats(user_id)
    _exchange_deletions()


def repeat_deletions() -> int:
    """
    Delete accounts again that came back with a backup.

    Return how many there were. This is safe to repeat at any time.
    """

    _exchange_deletions()
    returned = db.session.scalars(
        select(User)
        .join(
            AccountDeletion,
            (AccountDeletion.user_id == User.id)
            & (AccountDeletion.account_created_at == User.created_at),
        )
        .order_by(User.id)
        .with_for_update(of=User)
    ).all()

    for user in returned:
        _erase(user)

    db.session.commit()

    if returned:
        logger.warning(
            "Accounts from a backup were deleted again.",
            extra={"fields": {"accounts": len(returned)}},
        )

    return len(returned)


def _find_business_without_other_owner(user_id: int) -> str | None:
    owned = select(BusinessMember.business_id).where(
        BusinessMember.user_id == user_id, BusinessMember.role == Role.OWNER
    )

    return db.session.scalar(
        select(Business.name)
        .join(BusinessMember, BusinessMember.business_id == Business.id)
        .where(Business.id.in_(owned), BusinessMember.role == Role.OWNER)
        .group_by(Business.id)
        .having(func.count() == 1)
        .order_by(Business.name)
        .limit(1)
    )


def _erase(user: User) -> None:
    """Delete the person. The caller holds the row and commits."""

    user_id, created_at = user.id, user.created_at
    # Events have no link to an account, so no key deletes them.
    delete_events_of(
        db.session.scalars(
            select(ConsentRecord.id).where(ConsentRecord.user_id == user_id)
        ).all()
    )
    db.session.execute(
        delete(OfferClaim)
        .where(
            OfferClaim.user_id == user_id,
            OfferClaim.state != ClaimState.REDEEMED,
        )
        .execution_options(synchronize_session=False)
    )
    # A used place stays used, or the offer would have one too many.
    db.session.execute(
        update(OfferClaim)
        .where(OfferClaim.user_id == user_id)
        .values(user_id=None, code_hash=None, request_id=uuid4())
        .execution_options(synchronize_session=False)
    )
    # The history of a business says what was done, and no longer to whom.
    db.session.execute(
        update(BusinessChange)
        .where(
            BusinessChange.subject_id == user_id,
            BusinessChange.action.in_(
                [
                    ChangeAction.MEMBER_ADDED,
                    ChangeAction.MEMBER_CHANGED,
                    ChangeAction.MEMBER_REMOVED,
                ]
            ),
        )
        .values(subject_id=0)
        .execution_options(synchronize_session=False)
    )
    db.session.execute(
        insert(AccountDeletion)
        .values(user_id=user_id, account_created_at=created_at)
        .on_conflict_do_nothing()
    )
    # The keys of the other tables delete the rest.
    db.session.expunge(user)
    db.session.execute(
        delete(User)
        .where(User.id == user_id)
        .execution_options(synchronize_session=False)
    )


def _forget_chats(user_id: int) -> None:
    """A chat that can't be deleted now ends by itself after two hours."""

    try:
        current_app.extensions["search_session_repository"].delete_all(
            user_id
        )
    except RedisError as error:
        _warn(error)


def _exchange_deletions() -> None:
    """
    Make PostgreSQL and Redis know the same deletions.

    Without Redis nothing is lost. The next call makes up for it.
    """

    client: Redis | None = current_app.extensions.get("redis")

    if client is None:
        return

    try:
        shared = dict(map(_read, client.smembers(DELETIONS)))
        known = {
            (item.user_id, item.account_created_at): item.deleted_at
            for item in db.session.scalars(select(AccountDeletion))
        }

        if missing := known.keys() - shared.keys():
            client.sadd(
                DELETIONS,
                *(_write(*key, known[key]) for key in sorted(missing)),
            )
    except RedisError as error:
        db.session.rollback()
        _warn(error)
        return

    _remember(
        (*key, shared[key]) for key in sorted(shared.keys() - known.keys())
    )


def _remember(deletions: Iterable[tuple[int, datetime, datetime]]) -> None:
    for user_id, created_at, deleted_at in deletions:
        db.session.execute(
            insert(AccountDeletion)
            .values(
                user_id=user_id,
                account_created_at=created_at,
                deleted_at=deleted_at,
            )
            .on_conflict_do_nothing()
        )

    db.session.commit()


def _write(user_id: int, *times: datetime) -> str:
    in_utc = (time.astimezone(timezone.utc).isoformat() for time in times)

    return json.dumps([user_id, *in_utc])


def _read(value: bytes) -> tuple[tuple[int, datetime], datetime]:
    user_id, created_at, deleted_at = json.loads(value)

    return (
        (user_id, datetime.fromisoformat(created_at)),
        datetime.fromisoformat(deleted_at),
    )


def _warn(error: RedisError) -> None:
    logger.warning(
        "Redis could not be told about a deleted account.",
        extra={"fields": {"error": type(error).__name__}},
    )
