"""Checks that a person belongs to a business, and makes them its owner.

The admin looks up how to reach the business, never with a number from
the person, and tells a code to whoever answers there. The person enters
it. Only then can the admin approve.
"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from flask import current_app
from sqlalchemy import select

from app.businesses.catalog import create_business
from app.businesses.changes import lock_business, record_change
from app.businesses.members import BusinessNotFoundError
from app.businesses.models import (
    OPEN_STATES,
    BusinessMember,
    BusinessRequest,
    ChangeAction,
    CheckMethod,
    RequestState,
)
from app.businesses.permissions import Role
from app.businesses.requests import (
    RequestConflictError,
    RequestNotFoundError,
    can_enter_code,
    check_name_is_free,
    check_no_owner,
    check_open,
    close_request,
    forget_code,
    is_owned,
    lock_own,
    lock_request,
)
from app.catalog.models import Business
from app.demand.consent import lock_user
from app.demand.models import Community
from app.extensions import db
from app.models.user import User


MAX_TRIES = 5
CODE_LIFETIME = timedelta(days=7)
# Without letters and digits that look or sound the same.
ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"
CODE_LENGTH = 8


class WrongCodeError(ValueError):
    """Raised if the code is wrong. The try is already counted."""


class Waiting(NamedTuple):
    request: BusinessRequest
    email: str
    community: str
    has_owner: bool


def list_open() -> list[Waiting]:
    """Return what an admin has to look at, the oldest first."""

    return [
        Waiting(*row)
        for row in db.session.execute(
            select(
                BusinessRequest,
                User.email,
                Community.name,
                is_owned(BusinessRequest.business_id),
            )
            .join(User, User.id == BusinessRequest.user_id)
            .join(Community, Community.id == BusinessRequest.community_id)
            .where(BusinessRequest.state.in_(OPEN_STATES))
            .order_by(BusinessRequest.id)
        )
    ]


def start_check(
    number: int,
    reviewer_id: int,
    version: int,
    method: CheckMethod,
    now: datetime | None = None,
) -> tuple[BusinessRequest, str]:
    """
    Return a new code for the business. An earlier one stops working.

    It can't be shown again, because only its hash is saved.
    """

    now = now or datetime.now(timezone.utc)
    request = _lock_for_review(number, reviewer_id, version)

    if request.state == RequestState.CONFIRMED:
        raise RequestConflictError("The code was already entered.")

    if request.business_id is not None:
        check_no_owner(request.business_id)

    code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    request.state = RequestState.CHECKING
    request.method = method
    request.code_hash = _hash(request.id, code)
    request.code_expires_at = now + CODE_LIFETIME
    request.tries_left = MAX_TRIES
    request.version += 1
    db.session.commit()

    return request, f"{code[:4]}-{code[4:]}"


def enter_code(
    user_id: int, number: int, code: str, now: datetime | None = None
) -> BusinessRequest:
    """Confirm the request with the code that the admin gave away."""

    now = now or datetime.now(timezone.utc)
    request = lock_own(user_id, number)

    if request.state == RequestState.CONFIRMED:
        # The first answer may have been lost.
        db.session.rollback()
        return request

    if request.state != RequestState.CHECKING:
        raise RequestConflictError("This request does not wait for a code.")

    if not can_enter_code(request, now):
        raise RequestConflictError(
            "This code can’t be used any more. We will give the business a "
            "new one."
        )

    right = hmac.compare_digest(
        request.code_hash or b"",
        _hash(request.id, re.sub(r"[\s-]", "", code).upper()),
    )

    if not right:
        request.tries_left -= 1
        left = request.tries_left
        db.session.commit()
        raise WrongCodeError(
            f"This code is not right. You can try {left} more "
            f"{'time' if left == 1 else 'times'}."
            if left
            else "This code is not right. We will give the business a new one."
        )

    forget_code(request)
    request.state = RequestState.CONFIRMED
    request.confirmed_at = now
    request.version += 1
    db.session.commit()

    return request


def approve(
    number: int,
    reviewer_id: int,
    version: int,
    point: tuple[float, float] | None = None,
) -> BusinessRequest:
    """
    Make the person the owner. A new business is added with this point.

    All of it is one transaction. Two people who are approved for one
    business at the same moment wait for each other, and one is refused.
    """

    request = _lock_for_review(number, reviewer_id, version)

    if request.state != RequestState.CONFIRMED:
        raise RequestConflictError(
            "The person has to enter the code of the business first."
        )

    if request.is_new:
        business = _add_new(request, point)
    else:
        business = db.session.get_one(Business, request.business_id)
        check_no_owner(business.id)

    _make_owner(business, request.user_id, reviewer_id)
    request.business_id = business.id
    close_request(request, RequestState.APPROVED)
    db.session.commit()

    return request


def reject(
    number: int, reviewer_id: int, version: int, reason: str
) -> BusinessRequest:
    request = _lock_for_review(
        number, reviewer_id, version, needs_business=False
    )
    request.reason = reason
    close_request(request, RequestState.REJECTED)
    db.session.commit()

    return request


def _lock_for_review(
    number: int, reviewer_id: int, version: int, needs_business: bool = True
) -> BusinessRequest:
    """Return an open request that is still as the admin saw it."""

    row = db.session.execute(
        select(BusinessRequest.user_id, BusinessRequest.business_id).where(
            BusinessRequest.id == number
        )
    ).one_or_none()

    if row is None:
        raise RequestNotFoundError

    if row.user_id == reviewer_id:
        raise RequestConflictError("Another admin has to check your request.")

    # A closed business can't get an owner, but its request can still end.
    if needs_business and row.business_id is not None:
        try:
            lock_business(db.session.get_one(Business, row.business_id))
        except BusinessNotFoundError as error:
            raise RequestConflictError("This business is closed.") from error

    lock_user(row.user_id)
    request = lock_request(number)

    if request is None:
        raise RequestNotFoundError

    if request.version != version:
        raise RequestConflictError(
            "This changed in the meantime. Load the page again."
        )

    check_open(request)
    request.reviewer_id = reviewer_id

    return request


def _add_new(
    request: BusinessRequest, point: tuple[float, float] | None
) -> Business:
    if point is None:
        raise RequestConflictError("A new business needs its location.")

    # Two of the same name wait here for each other.
    db.session.get(
        Community, request.community_id, with_for_update={"key_share": True}
    )
    check_name_is_free(request.community_id, request.name)

    return create_business(request.community_id, request.name, *point)


def _make_owner(business: Business, user_id: int, reviewer_id: int) -> None:
    member = db.session.get(BusinessMember, (business.id, user_id))
    before = {"role": member.role} if member else None

    if member is None:
        db.session.add(
            BusinessMember(
                business_id=business.id,
                user_id=user_id,
                is_synthetic=business.is_synthetic,
                role=Role.OWNER,
            )
        )
    else:
        member.role = Role.OWNER

    record_change(
        business,
        reviewer_id,
        ChangeAction.MEMBER_CHANGED if member else ChangeAction.MEMBER_ADDED,
        user_id,
        before=before,
        after={"role": Role.OWNER},
    )


def _hash(number: int, code: str) -> bytes:
    """Without the secret key, a copy of the database gives no codes."""

    return hmac.digest(
        str(current_app.config["SECRET_KEY"]).encode(),
        f"business-request:{number}:{code}".encode(),
        hashlib.sha256,
    )
