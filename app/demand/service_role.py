"""The database role of the Go events service."""

from psycopg2 import sql

from app.extensions import db


# Only what its SQL needs. It can't read who a person is, delete or
# change an event, or change a table.
GRANTS = (
    "SELECT (id, is_synthetic) ON communities",
    "SELECT ON demand_person_codes",
    "INSERT, SELECT (id, schema_version, received_at) ON demand_events",
    "SELECT, INSERT (event_id), "
    "UPDATE (attempts, next_attempt_at, leased_until, sent_at) "
    "ON event_outbox",
)


def set_up_service_role(name: str, password: str) -> None:
    """Create the role, or bring its password and rights up to date."""

    role = sql.Identifier(name)
    connection = db.engine.raw_connection()

    try:
        with connection.cursor() as cursor:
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
                    "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {}"
                ).format(role)
            )

            for grant in GRANTS:
                cursor.execute(
                    sql.SQL("GRANT " + grant + " TO {}").format(role)
                )

        connection.commit()
    finally:
        # Closing also undoes an unfinished change.
        connection.close()


def _owns_tables(cursor, name: str) -> bool:
    cursor.execute(
        "SELECT EXISTS (SELECT 1 FROM pg_tables WHERE tableowner = %s)",
        (name,),
    )

    return cursor.fetchone()[0]
