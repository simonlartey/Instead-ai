"""Lets the owners of a business manage its people.

All changes to one business wait for each other. Only then is it checked
again that the person is still an owner, and that an owner stays. So two
owners who remove each other at the same moment can't both succeed. See
docs/adr/0015-business-team.md.

The commands in app/commands.py don't use this. They are for the people
who run Instead, and also help a business that lost its owner.
"""

from typing import NamedTuple

from sqlalchemy import func, select

from app.businesses.changes import lock_business, record_change
from app.businesses.members import (
    MemberError,
    find_membership,
    find_user,
)
from app.businesses.models import BusinessMember, ChangeAction
from app.businesses.permissions import Permission, Role
from app.catalog.models import Business
from app.extensions import db
from app.models.user import User


MAX_MEMBERS = 50


class MemberNotFoundError(LookupError):
    """Raised if this person is not in this business."""


class TeamConflictError(ValueError):
    """Raised when a change does not fit the team as it is now."""


class TeamMember(NamedTuple):
    user_id: int
    email: str
    role: Role


def list_team(business: Business) -> list[TeamMember]:
    return [
        TeamMember(user_id, email, Role(role))
        for user_id, email, role in db.session.execute(
            select(User.id, User.email, BusinessMember.role)
            .join(BusinessMember, BusinessMember.user_id == User.id)
            .where(BusinessMember.business_id == business.id)
            .order_by(User.email)
        )
    ]


def add_to_team(
    business: Business, actor_id: int, email: str, role: Role
) -> tuple[TeamMember, bool]:
    """
    Add a person who has an account. Return if the person is new.

    The same request again changes nothing.
    """

    _start(business, actor_id)

    try:
        user = find_user(email)
    except MemberError:
        user = None

    # Both get the same answer, which says no more than it must.
    if user is None or user.is_synthetic != business.is_synthetic:
        raise MemberError(
            "Nobody with this email can be added. They have to sign in to "
            "Instead once before."
        )

    member = db.session.get(BusinessMember, (business.id, user.id))

    if member is not None:
        if member.role != role:
            raise TeamConflictError(
                "This person is already in the team, with another role."
            )

        return TeamMember(user.id, user.email, role), False

    if _count(business) >= MAX_MEMBERS:
        raise TeamConflictError(
            f"A team can have up to {MAX_MEMBERS} people."
        )

    db.session.add(
        BusinessMember(
            business_id=business.id,
            user_id=user.id,
            is_synthetic=business.is_synthetic,
            role=role,
        )
    )
    record_change(
        business,
        actor_id,
        ChangeAction.MEMBER_ADDED,
        user.id,
        after={"role": role},
    )
    db.session.commit()

    return TeamMember(user.id, user.email, role), True


def change_role(
    business: Business, actor_id: int, user_id: int, seen: Role, role: Role
) -> None:
    """Change a role, if it is still the one that the owner saw."""

    _start(business, actor_id)
    member = _find(business, user_id)

    # Also after a lost answer, when the first request did it.
    if member.role == role:
        return

    _check(business, member, seen)
    record_change(
        business,
        actor_id,
        ChangeAction.MEMBER_CHANGED,
        user_id,
        before={"role": member.role},
        after={"role": role},
    )
    member.role = role
    db.session.commit()


def remove_from_team(
    business: Business, actor_id: int, user_id: int, seen: Role
) -> None:
    _start(business, actor_id)
    member = _find(business, user_id)
    _check(business, member, seen)
    record_change(
        business,
        actor_id,
        ChangeAction.MEMBER_REMOVED,
        user_id,
        before={"role": member.role},
    )
    db.session.delete(member)
    db.session.commit()


def _start(business: Business, actor_id: int) -> None:
    """Wait for other changes. The person may have lost the role by then."""

    lock_business(business)
    find_membership(actor_id, business.id, Permission.MANAGE_TEAM)


def _find(business: Business, user_id: int) -> BusinessMember:
    member = db.session.scalar(
        select(BusinessMember)
        .where(
            BusinessMember.business_id == business.id,
            BusinessMember.user_id == user_id,
        )
        # Never the one from before the wait.
        .execution_options(populate_existing=True)
    )

    if member is None:
        raise MemberNotFoundError

    return member


def _check(business: Business, member: BusinessMember, seen: Role) -> None:
    """Call this before a member gets another role or none."""

    if member.role != seen:
        raise TeamConflictError(
            "Somebody changed this in the meantime. Load it again."
        )

    if member.role == Role.OWNER and _count(business, Role.OWNER) == 1:
        raise TeamConflictError(
            "A business needs an owner. Make somebody else an owner first."
        )


def _count(business: Business, role: Role | None = None) -> int:
    query = (
        select(func.count())
        .select_from(BusinessMember)
        .where(BusinessMember.business_id == business.id)
    )

    if role is not None:
        query = query.where(BusinessMember.role == role)

    return db.session.scalar(query) or 0
