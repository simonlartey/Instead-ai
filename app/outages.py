"""Tells an outage of the database from a mistake in one item."""

from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError


def is_outage(error: DBAPIError) -> bool:
    """Say whether the database, and not the event, is the problem."""

    # Lost connections, no resources, shutdowns and deadlocks.
    return error.connection_invalidated or isinstance(
        error, (InterfaceError, OperationalError)
    )
