"""Lets the database hide the rows of all other businesses.

app/businesses/access.py decides who may open a route. This is a second
line behind it: from then on, each transaction of the request has a role
that sees the private rows of one business only. If a query forgets to
name the business, it finds nothing more. The rules are in the migration
that adds them. See docs/adr/0022-tenant-rows.md.
"""

from typing import Any

from flask import g, has_request_context
from sqlalchemy import Connection, event, text
from sqlalchemy.orm import Session, SessionTransaction

from app.extensions import db


BUSINESS_ROLE = "instead_business"

# Both end with the transaction, so a connection that goes back to the
# pool never keeps the business of somebody else.
_ENTER = text(
    "SELECT set_config('app.business_id', :business_id, true), "
    "set_config('role', :role, true)"
)


def stay_in_business(business_id: int) -> None:
    """Keep the rest of this request inside one business."""

    g.only_business_id = business_id
    _enter(db.session.connection())


def leave_business(error: BaseException | None = None) -> None:
    """End the role with the request, whatever happens to the session."""

    if g.pop("only_business_id", None) is not None:
        db.session.rollback()


def _enter(connection: Connection) -> None:
    connection.execute(
        _ENTER, {"business_id": str(g.only_business_id), "role": BUSINESS_ROLE}
    )


@event.listens_for(db.session, "after_begin")
def _enter_again(
    session: Session, transaction: SessionTransaction, connection: Any
) -> None:
    """A commit ends the role too, so each new transaction starts here."""

    if has_request_context() and "only_business_id" in g:
        _enter(connection)
