"""Finds, adds and removes the people of a business."""

from collections import defaultdict
from typing import NamedTuple

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.businesses.models import BusinessMember
from app.businesses.permissions import Permission, Role, list_permissions
from app.catalog.models import Business, BusinessStatus
from app.extensions import db
from app.models.user import User


# The largest ID that the database can hold.
_LARGEST_ID = 2**31 - 1


class BusinessNotFoundError(LookupError):
    """
    Raised if there is no such business for this person.

    It never says if the business exists.
    """


class MemberError(ValueError):
    """Raised when a person can't be added or removed."""


class Membership(NamedTuple):
    business: Business
    role: Role


def list_memberships(user_id: int) -> list[Membership]:
    """Return the active businesses of this person, by name."""

    return [
        Membership(business, Role(role))
        for business, role in db.session.execute(
            select(Business, BusinessMember.role)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(
                BusinessMember.user_id == user_id,
                Business.status == BusinessStatus.ACTIVE,
            )
            .order_by(Business.name, Business.id)
        )
    ]


def can_open_portal(user_id: int) -> bool:
    """Return if this person may do anything in some business."""

    return any(
        list_permissions(membership.role)
        for membership in list_memberships(user_id)
    )


def find_membership(
    user_id: int, business_id: int, permission: Permission
) -> Membership:
    """
    Return the business if this person may do this in it.

    It is read from the database each time, so a person who is removed
    loses access with the next request.
    """

    row = None

    if business_id <= _LARGEST_ID:
        row = db.session.execute(
            select(Business, BusinessMember.role)
            .join(BusinessMember, BusinessMember.business_id == Business.id)
            .where(
                BusinessMember.user_id == user_id,
                BusinessMember.business_id == business_id,
                Business.status == BusinessStatus.ACTIVE,
            )
        ).one_or_none()

    if row is None or permission not in list_permissions(row[1]):
        raise BusinessNotFoundError

    return Membership(row[0], Role(row[1]))


def list_members() -> list[tuple[Business, list[tuple[str, str]]]]:
    """Return every business with the email and role of its people."""

    people: dict[int, list[tuple[str, str]]] = defaultdict(list)

    for business_id, email, role in db.session.execute(
        select(BusinessMember.business_id, User.email, BusinessMember.role)
        .join(User, User.id == BusinessMember.user_id)
        .order_by(User.email)
    ):
        people[business_id].append((email, role))

    return [
        (business, people[business.id])
        for business in db.session.scalars(
            select(Business).order_by(Business.id)
        )
    ]


def add_member(business_id: int, email: str, role: Role) -> bool:
    """Add a person, or change the role. Return if the person is new."""

    business = db.session.get(Business, business_id)
    user = _find_user(email)

    if business is None:
        raise MemberError("There is no business with this ID.")

    if user.is_synthetic != business.is_synthetic:
        raise MemberError(
            "Invented people belong to invented businesses only, and real "
            "people to real ones."
        )

    is_new = (
        db.session.get(BusinessMember, (business_id, user.id)) is None
    )
    db.session.execute(
        insert(BusinessMember)
        .values(
            business_id=business_id,
            user_id=user.id,
            is_synthetic=user.is_synthetic,
            role=role,
        )
        .on_conflict_do_update(
            index_elements=["business_id", "user_id"], set_={"role": role}
        )
    )
    db.session.commit()

    return is_new


def remove_member(business_id: int, email: str) -> None:
    removed = db.session.execute(
        delete(BusinessMember)
        .where(
            BusinessMember.business_id == business_id,
            BusinessMember.user_id == _find_user(email).id,
        )
        .returning(BusinessMember.user_id)
    ).all()
    db.session.commit()

    if not removed:
        raise MemberError("This person is not in this business.")


def _find_user(email: str) -> User:
    user = db.session.scalar(
        select(User).where(func.lower(User.email) == email.strip().lower())
    )

    if user is None:
        raise MemberError("Nobody with this email has signed in yet.")

    return user
