"""Which workspace a person used last, and where they start after sign-in.

There are two: the personal one, which everybody has, and the business
one for people of a business. A choice is only a memory. It gives no
rights, and what a person may open is checked with each request. See
docs/adr/0031-workspaces.md.
"""

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from app.businesses.members import (
    BusinessNotFoundError,
    can_open_portal,
    list_memberships,
)
from app.businesses.models import WorkspaceChoice
from app.businesses.permissions import list_permissions
from app.extensions import db


def starts_in_business(user_id: int) -> bool:
    """
    Return if this person starts in the business workspace.

    People of a business do, until they choose the personal one.
    """

    if not can_open_portal(user_id):
        return False

    choice = db.session.get(WorkspaceChoice, user_id)

    return choice is None or not choice.is_personal


def find_last_business(user_id: int) -> int | None:
    """Return the last business, if this person can still open it."""

    choice = db.session.get(WorkspaceChoice, user_id)

    if choice is None or choice.business_id not in _list_open(user_id):
        return None

    return choice.business_id


def remember_workspace(user_id: int, business_id: int | None) -> None:
    """
    Save where this person is now. No business is the personal workspace.

    The last business stays, for the way back.
    """

    open_ids = _list_open(user_id)

    if business_id is None and not open_ids:
        # There is nothing to choose yet. Without a row, somebody who joins
        # a business later starts there.
        return

    if business_id is not None and business_id not in open_ids:
        raise BusinessNotFoundError

    here: dict[str, int | bool] = {"is_personal": business_id is None}

    if business_id is not None:
        here["business_id"] = business_id

    try:
        db.session.execute(
            insert(WorkspaceChoice)
            .values(user_id=user_id, **here)
            .on_conflict_do_update(index_elements=["user_id"], set_=here)
        )
        db.session.commit()
    except IntegrityError as error:
        # Somebody took them out of the business in this moment.
        db.session.rollback()
        raise BusinessNotFoundError from error


def _list_open(user_id: int) -> set[int]:
    return {
        business.id
        for business, role in list_memberships(user_id)
        if list_permissions(role)
    }
