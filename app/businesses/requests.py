"""Lets a person ask to manage a business.

A request gives no rights. An admin first checks that the person can be
reached at the business, and only an approval adds an owner. See
docs/adr/0030-business-requests.md.

Everything here locks a business before a person and a person before a
request, like the code that deletes accounts.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, NamedTuple
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, select

from app.businesses.models import (
    OPEN_STATES,
    BusinessMember,
    BusinessRequest,
    RequestState,
)
from app.businesses.permissions import Role
from app.catalog.models import Business, BusinessStatus
from app.demand.consent import lock_user
from app.demand.models import Community
from app.extensions import db
from app.models.user import User


MAX_OPEN_REQUESTS = 3
MAX_MATCHES = 10
# How long somebody can still look up how their request ended.
REQUEST_RETENTION = timedelta(days=90)


class RequestNotFoundError(LookupError):
    """Raised if there is no such request for this person."""


class RequestConflictError(ValueError):
    """Raised when this can't be done now. The text is for the person."""


class Match(NamedTuple):
    business: Business
    has_owner: bool


def list_areas(user: User) -> list[Community]:
    return list(
        db.session.scalars(
            select(Community)
            .where(Community.is_synthetic == user.is_synthetic)
            .order_by(Community.name)
        )
    )


def find_matches(user: User, community_id: int, name: str) -> list[Match]:
    """Return businesses of this area whose name contains these words."""

    return [
        Match(business, has_owner)
        for business, has_owner in db.session.execute(
            select(Business, is_owned(Business.id))
            .where(
                Business.community_id == community_id,
                Business.is_synthetic == user.is_synthetic,
                Business.status == BusinessStatus.ACTIVE,
                Business.name.icontains(name, autoescape=True),
            )
            .order_by(Business.name, Business.id)
            .limit(MAX_MATCHES)
        )
    ]


def list_own(user_id: int) -> list[BusinessRequest]:
    return list(
        db.session.scalars(
            select(BusinessRequest)
            .where(BusinessRequest.user_id == user_id)
            .order_by(BusinessRequest.id.desc())
        )
    )


def ask_to_register(
    user: User,
    request_id: UUID,
    community_id: int,
    name: str,
    address: str,
    message: str | None,
) -> tuple[BusinessRequest, bool]:
    """Ask for a business that Instead does not know yet."""

    if known := _start(user, request_id):
        return known, False

    community = db.session.get(Community, community_id)

    if community is None or community.is_synthetic != user.is_synthetic:
        raise RequestConflictError("Choose an area from the list.")

    check_name_is_free(community_id, name)

    return _save(
        BusinessRequest(
            user_id=user.id,
            is_synthetic=user.is_synthetic,
            community_id=community_id,
            is_new=True,
            name=name,
            address=address,
            message=message,
            request_id=request_id,
        )
    )


def ask_to_claim(
    user: User, request_id: UUID, business_id: int, message: str | None
) -> tuple[BusinessRequest, bool]:
    """Ask for a business that is there and has no owner."""

    if known := _start(user, request_id):
        return known, False

    business = db.session.get(Business, business_id)

    if (
        business is None
        or business.is_synthetic != user.is_synthetic
        or business.status != BusinessStatus.ACTIVE
    ):
        raise RequestConflictError("Choose a business from the list.")

    check_no_owner(business_id)

    if db.session.scalar(
        select(BusinessRequest.id).where(
            BusinessRequest.user_id == user.id,
            BusinessRequest.business_id == business_id,
            BusinessRequest.state.in_(OPEN_STATES),
        )
    ):
        raise RequestConflictError("You already asked for this business.")

    return _save(
        BusinessRequest(
            user_id=user.id,
            is_synthetic=user.is_synthetic,
            community_id=business.community_id,
            is_new=False,
            business_id=business_id,
            name=business.name,
            message=message,
            request_id=request_id,
        )
    )


def withdraw(user_id: int, number: int) -> BusinessRequest:
    """Take a request back. Safe to repeat."""

    request = lock_own(user_id, number)

    if request.state != RequestState.WITHDRAWN:
        check_open(request)
        close_request(request, RequestState.WITHDRAWN)

    db.session.commit()

    return request


def delete_old_requests(now: datetime | None = None) -> None:
    """The history of a business still says who became its owner."""

    now = now or datetime.now(timezone.utc)
    db.session.execute(
        delete(BusinessRequest).where(
            BusinessRequest.closed_at <= now - REQUEST_RETENTION
        )
    )
    db.session.commit()


def can_enter_code(request: BusinessRequest, now: datetime) -> bool:
    return (
        request.state == RequestState.CHECKING
        and request.tries_left > 0
        and request.code_expires_at is not None
        and request.code_expires_at > now
    )


def lock_own(user_id: int, number: int) -> BusinessRequest:
    lock_user(user_id)
    request = lock_request(number)

    if request is None or request.user_id != user_id:
        raise RequestNotFoundError

    return request


def lock_request(number: int) -> BusinessRequest | None:
    return db.session.get(
        BusinessRequest, number, with_for_update=True, populate_existing=True
    )


def check_open(request: BusinessRequest) -> None:
    if request.state not in OPEN_STATES:
        raise RequestConflictError("This request is closed.")


def close_request(request: BusinessRequest, state: RequestState) -> None:
    forget_code(request)
    request.state = state
    request.closed_at = datetime.now(timezone.utc)
    request.version += 1


def forget_code(request: BusinessRequest) -> None:
    request.code_hash = request.code_expires_at = None
    request.tries_left = 0


def check_name_is_free(community_id: int, name: str) -> None:
    """Or somebody could go around the owner with a second entry."""

    if db.session.scalar(
        select(Business.id)
        .where(
            Business.community_id == community_id,
            Business.status == BusinessStatus.ACTIVE,
            func.lower(Business.name) == func.lower(name),
        )
        .limit(1)
    ):
        raise RequestConflictError(
            "This area already has a business with this name. Choose it from "
            "the list, or add the street to the name of another branch."
        )


def check_no_owner(business_id: int) -> None:
    if db.session.scalar(select(is_owned(business_id))):
        raise RequestConflictError(
            "This business already has an owner. They can add people in the "
            "business portal under “Your team”."
        )


def is_owned(business_id: Any) -> ColumnElement[bool]:
    """Takes a number, or the column of a larger query."""

    return (
        select(BusinessMember.user_id)
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.role == Role.OWNER,
        )
        .exists()
    )


def _start(user: User, request_id: UUID) -> BusinessRequest | None:
    """Wait for other requests of this person. Return this one if known."""

    lock_user(user.id)
    known = db.session.scalar(
        select(BusinessRequest).where(
            BusinessRequest.user_id == user.id,
            BusinessRequest.request_id == request_id,
        )
    )

    if known is not None:
        return known

    count = db.session.scalar(
        select(func.count())
        .select_from(BusinessRequest)
        .where(
            BusinessRequest.user_id == user.id,
            BusinessRequest.state.in_(OPEN_STATES),
        )
    )

    if (count or 0) >= MAX_OPEN_REQUESTS:
        raise RequestConflictError(
            f"You can have up to {MAX_OPEN_REQUESTS} open requests."
        )

    return None


def _save(request: BusinessRequest) -> tuple[BusinessRequest, bool]:
    db.session.add(request)
    db.session.commit()

    return request, True
