import os
import runpy
from pathlib import Path

import pytest
from sqlalchemy import make_url, text

from app import create_app
from app.extensions import db
from app.models import User


# The database that infra/compose.yaml creates for tests.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql://instead:local-only@127.0.0.1:55432/instead_test",
)

if "test" not in (make_url(TEST_DATABASE_URL).database or ""):
    raise pytest.UsageError(
        "The tests empty their database, so its name must contain "
        '"test".'
    )


MIGRATIONS = Path(__file__).parents[1] / "migrations/versions"


class TestConfig:
    TESTING = True
    ENVIRONMENT = "test"
    SECRET_KEY = "test-secret-key"
    DEMAND_CODE_KEY = "test-demand-code-key"
    SQLALCHEMY_DATABASE_URI = TEST_DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False


def read_row_rules():
    """The models don't know who sees which row. The migration does."""

    [path] = MIGRATIONS.glob("5e9d3c71ab84_*.py")

    return runpy.run_path(str(path))["UPGRADE"]


@pytest.fixture(scope="session")
def engine():
    """Create the tables once, because it is slow."""

    app = create_app(TestConfig)

    with app.app_context():
        with db.engine.begin() as connection:
            for name in ("postgis", "vector"):
                connection.execute(
                    text(f"CREATE EXTENSION IF NOT EXISTS {name}")
                )

        db.drop_all()
        db.create_all()

        with db.engine.begin() as connection:
            for statement in read_row_rules():
                connection.execute(text(statement))

        engine = db.engine

    # No app stays active here, or commands would use its settings.
    yield engine

    with app.app_context():
        db.drop_all()


@pytest.fixture()
def database(engine):
    """Empty the tables after a test."""

    yield

    names = ", ".join(table.name for table in db.metadata.sorted_tables)

    with engine.begin() as connection:
        # Fail instead of waiting if a test left a transaction open.
        connection.execute(text("SET LOCAL lock_timeout = '5s'"))
        connection.execute(
            text(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
        )


@pytest.fixture()
def app(database):
    app = create_app(TestConfig)

    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def signed_in_client(app):
    """Return a client with a signed-in student."""

    with app.app_context():
        user = User(
            email="student@example.com",
            display_name="Test Student",
        )
        db.session.add(user)
        db.session.commit()
        user_id = user.id

    client = app.test_client()

    with client.session_transaction() as session:
        session["user_id"] = user_id

    return client
