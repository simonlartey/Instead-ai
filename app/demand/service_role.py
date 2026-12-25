"""The database roles of the Go events service and of the workers."""

from contextlib import closing
from typing import Any

from psycopg2 import sql

from app.extensions import db


# Only what their SQL needs. None of them can read who a person is, change
# an event, or change a table.
EVENTS_SERVICE_GRANTS = (
    "SELECT (id, is_synthetic) ON communities",
    "SELECT ON demand_person_codes",
    "INSERT, SELECT (id, schema_version, received_at) ON demand_events",
    "SELECT, INSERT (event_id), "
    "UPDATE (attempts, next_attempt_at, leased_until, sent_at) "
    "ON event_outbox",
)
WORKER_GRANTS = (
    "SELECT (id, is_synthetic, time_zone, minimum_group_size, "
    "counted_from), UPDATE (counted_from) ON communities",
    # A trigger on communities reads this for areas that are not invented.
    "SELECT (id) ON deployment_mark",
    # It deletes events that are 30 days old.
    "SELECT, DELETE ON demand_events",
    "SELECT, UPDATE (attempts, next_attempt_at, leased_until, sent_at) "
    "ON event_outbox",
    "SELECT, INSERT ON processing_receipts",
    "SELECT, INSERT, UPDATE, DELETE ON failed_events",
    "SELECT, INSERT, UPDATE, DELETE ON demand_aggregates",
)
# The reader of sentences, which exist only for invented areas.
READER_GRANTS = (
    "SELECT ON need_phrases",
    "SELECT, INSERT, UPDATE ON need_readings",
    "SELECT, INSERT, UPDATE ON need_vectors",
)
# The messenger knows whom to tell by a number, never by name or email. It
# can't read demand events, so it can't connect them to a person.
MESSENGER_GRANTS = (
    "SELECT ON limited_offers",
    "SELECT ON businesses",
    "SELECT ON business_members",
    "SELECT (id, user_id, community_id, status, category, budget_cents, "
    "time_window, needs, created_at) ON consumer_requests",
    "SELECT ON message_agreements",
    "SELECT ON offer_interests",
    "SELECT, UPDATE (attempts, next_attempt_at, reason, done_at, failed_at) "
    "ON message_jobs",
    "SELECT, INSERT ON offer_messages",
    "USAGE ON SEQUENCE offer_messages_id_seq",
)


def set_up_service_role(
    name: str, password: str, grants: tuple[str, ...]
) -> None:
    """Create the role, or bring its password and rights up to date."""

    role = sql.Identifier(name)
    connection = db.engine.raw_connection()

    try:
        with closing(connection.cursor()) as cursor:
            cursor.execute(
                "SELECT rolsuper FROM pg_roles WHERE rolname = %s", (name,)
            )
            found = cursor.fetchone()

            # A typing mistake must not take the rights of an owner.
            if found and (found[0] or _owns_tables(cursor, name)):
                raise ValueError(f"{name} is not a role for a service.")

            cursor.execute(
                sql.SQL(
                    "{} ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "PASSWORD {}"
                ).format(
                    sql.SQL("ALTER" if found else "CREATE"),
                    role,
                    sql.Literal(password),
                )
            )
            cursor.execute(
                sql.SQL(
                    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}; "
                    "REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}"
                ).format(role=role)
            )

            for grant in grants:
                cursor.execute(
                    sql.SQL("GRANT " + grant + " TO {}").format(role)
                )

        connection.commit()
    finally:
        # Closing also undoes an unfinished change.
        connection.close()


def _owns_tables(cursor: Any, name: str) -> bool:
    cursor.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_tables WHERE tableowner = %s)",
        (name,),
    )

    return cursor.fetchone()[0]
