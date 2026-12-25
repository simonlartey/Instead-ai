"""The catalog migration on a database that is already in use."""

import pytest
from sqlalchemy import create_engine, make_url, text

from tests.conftest import TEST_DATABASE_URL
from tests.test_deployment_mark import FLASK, new_database, run  # noqa: F401


BEFORE = "e3a9c7d25f14"
ROLE = "instead_test_owner"
# The role belongs to the server, so other tests may have made it.
LET_IN = f"""
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'instead_business')
    THEN
        CREATE ROLE instead_business NOLOGIN;
    END IF;
    GRANT instead_business TO {ROLE};
END $$
"""

PHASE_1_DATA = """
INSERT INTO communities (name, latitude, longitude, radius_km, time_zone,
    minimum_group_size, is_synthetic)
VALUES ('Riverton', 44.5, -69.6, 15, 'America/New_York', 11, false);
INSERT INTO demand_person_codes VALUES ('code');
INSERT INTO demand_events (id, schema_version, event_type, source,
    community_id, is_synthetic, person_code, category, currency, needs,
    occurred_at)
SELECT gen_random_uuid(), 1, 'need_requested', 'app', id, false, 'code',
    'meals', 'USD', '{}', now() FROM communities;
INSERT INTO event_outbox (event_id) SELECT id FROM demand_events;
INSERT INTO processing_receipts (event_id, worker)
SELECT id, 'test' FROM demand_events;
INSERT INTO demand_aggregates (community_id, day, category, time_window,
    signal, people, formula_version)
SELECT id, current_date, 'meals', 'any', 'requested', 1, 1 FROM communities;
"""
TABLES = (
    "communities",
    "demand_events",
    "event_outbox",
    "processing_receipts",
    "demand_aggregates",
)


def read_all(engine):
    with engine.connect() as connection:
        return {
            table: connection.execute(text(f"SELECT * FROM {table}")).all()
            for table in TABLES
        }


def test_phase_1_data_stays_as_it_is(new_database):  # noqa: F811
    engine = create_engine(new_database)

    def migrate(*command):
        result = run([*FLASK, "db", *command], new_database)
        assert result.returncode == 0, result.stderr

    migrate("downgrade", BEFORE)

    with engine.begin() as connection:
        connection.execute(text(PHASE_1_DATA))

    before = read_all(engine)
    assert all(before.values())

    migrate("upgrade")
    migrate("check")
    assert read_all(engine) == before

    migrate("downgrade", BEFORE)
    assert read_all(engine) == before

    migrate("upgrade")
    assert read_all(engine) == before
    engine.dispose()


@pytest.fixture()
def owned_database():
    """Create an empty database whose owner may not add extensions."""

    url = make_url(TEST_DATABASE_URL)
    name = f"{url.database}_owner"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    remove = (
        f"DROP DATABASE IF EXISTS {name} WITH (FORCE)",
        f"DROP ROLE IF EXISTS {ROLE}",
    )

    with admin.connect() as connection:
        for statement in (
            *remove,
            f"CREATE ROLE {ROLE} LOGIN NOSUPERUSER PASSWORD 'local-only'",
            f"CREATE DATABASE {name} OWNER {ROLE}",
        ):
            connection.execute(text(statement))

    as_admin = url.set(database=name)
    yield (
        as_admin,
        as_admin.set(
            username=ROLE, password="local-only"
        ).render_as_string(hide_password=False),
    )

    with admin.connect() as connection:
        for statement in remove:
            connection.execute(text(statement))
    admin.dispose()


def test_an_owner_with_few_rights(owned_database):
    as_admin, address = owned_database
    result = run([*FLASK, "db", "upgrade", BEFORE], address)
    assert result.returncode == 0, result.stderr
    engine = create_engine(as_admin)

    for message, statement in (
        ("The catalog needs PostGIS", "CREATE EXTENSION postgis"),
        ("need pgvector", "CREATE EXTENSION vector"),
        ("need the role instead_business", LET_IN),
    ):
        result = run([*FLASK, "db", "upgrade"], address)
        assert result.returncode != 0
        assert message in result.stderr

        # An administrator adds it once.
        with engine.begin() as connection:
            assert connection.scalar(
                text("SELECT version_num FROM alembic_version")
            ) == BEFORE
            connection.execute(text(statement))

    engine.dispose()

    for command in (["upgrade"], ["check"], ["downgrade", BEFORE]):
        result = run([*FLASK, "db", *command], address)
        assert result.returncode == 0, result.stderr
