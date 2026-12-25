"""Checks each request to a business route, before the route runs.

A route names the permission that it needs. Who asks comes from the
session, and the role from the database. Nothing that a browser sends
can choose a role.
"""

from collections.abc import Callable
from typing import Any, TypeVar

from flask import current_app, g, request

from app.businesses.isolation import stay_in_business
from app.businesses.members import (
    BusinessNotFoundError,
    Membership,
    find_membership,
)
from app.businesses.permissions import Permission


View = TypeVar("View", bound=Callable[..., Any])

_MARK = "business_permission"


class NotSignedInError(PermissionError):
    """Raised if nobody is signed in."""


def requires(permission: Permission) -> Callable[[View], View]:
    """Name the permission of a route. Put this directly above it."""

    def mark(view: View) -> View:
        setattr(view, _MARK, permission)

        return view

    return mark


def permission_of(view: Callable[..., Any] | None) -> Permission | None:
    return getattr(view, _MARK, None)


def check_access() -> None:
    """Run before each business route. Without a permission, deny it."""

    if g.current_user is None:
        raise NotSignedInError

    permission = permission_of(
        current_app.view_functions.get(request.endpoint or "")
    )
    business_id = (request.view_args or {}).get("business_id")

    if permission is None or not isinstance(business_id, int):
        raise BusinessNotFoundError

    g.membership = find_membership(
        g.current_user.id, business_id, permission
    )
    stay_in_business(business_id)


def current_membership() -> Membership:
    membership: Membership = g.membership

    return membership
