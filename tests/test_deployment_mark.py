import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import DBAPIError

from app import create_app
from app.startup import StartupError, check_database
from tests.conftest import TEST_DATABASE_URL, TestConfig


FLASK = [sys.executable, "-m", "flask", "--app", "run.py"]


def run(command, address, environment="demo"):
    return subprocess.run(
        command,
        cwd=Path(__file__).parents[1],
        env={
            **os.environ,
            "APP_ENV": environment,
            "FLASK_ENV": "",
            "SECRET_KEY": "a-long-random-value",
            "DEMAND_CODE_KEY": "another-long-random-value",
            "DATABASE_URL": address,
            "PLACES_PROVIDER": "mock",
            "ASSISTANT_PROVIDER": "fake",
            "GOOGLE_OAUTH_CLIENT_ID": "",
            "GOOGLE_OAUTH_CLIENT_SECRET": "",
            "PLACES_API_KEY": "",
            "MAPS_JAVASCRIPT_API_KEY": "",
            "GOOGLE_MAP_ID": "",
            "OPENAI_API_KEY": "",
        },
        capture_output=True,
        text=True,
    )


@pytest.fixture()
def new_database():
    """Create an empty database with the real migrations applied."""

    url = make_url(TEST_DATABASE_URL)
    name = f"{url.database}_mark"
    admin = create_engine(url, isolation_level="AUTOCOMMIT")

    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {name}"))
        connection.execute(text(f"CREATE DATABASE {name}"))

    address = url.set(database=name).render_as_string(
        hide_password=False
    )
    result = run([*FLASK, "db", "upgrade"], address)
    assert result.returncode == 0, result.stderr

    yield address

    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


def start(address, environment):
    return run([sys.executable, "-c", "import run"], address, environment)


def test_mark_ties_a_database_to_the_demo(new_database):
    result = start(new_database, "demo")
    assert result.returncode == 3
    assert "not marked as a demo" in result.stderr

    # Commands still work without the mark, and can be repeated.
    for expected in ("is now a demo", "is already a demo"):
        result = run([*FLASK, "demo", "mark"], new_database)
        assert expected in result.stdout, result.stderr

    assert start(new_database, "demo").returncode == 0

    for environment in ("", "development", "test", "production"):
        result = start(new_database, environment)
        assert result.returncode == 3
        assert "belongs to the demo" in result.stderr

    assert run([*FLASK, "db", "upgrade"], new_database).returncode == 0
    assert run([*FLASK, "db", "check"], new_database).returncode == 0

    engine = create_engine(new_database)
    for statement in (
        "UPDATE deployment_mark SET created_at = now()",
        "DELETE FROM deployment_mark",
        "TRUNCATE deployment_mark",
    ):
        with pytest.raises(DBAPIError, match="permanent"):
            with engine.begin() as connection:
                connection.execute(text(statement))

    for values in ("(1, 'demo')", "(2, 'demo')"):
        with pytest.raises(DBAPIError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO deployment_mark (id, mark) "
                        f"VALUES {values}"
                    )
                )
    engine.dispose()

    result = run([*FLASK, "db", "downgrade", "544fe5b70188"], new_database)
    assert result.returncode != 0
    assert start(new_database, "demo").returncode == 0


def test_only_an_empty_database_can_be_marked(new_database):
    engine = create_engine(new_database)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (email, display_name, created_at, "
                "updated_at) VALUES ('a@example.com', 'A', now(), now())"
            )
        )
    engine.dispose()

    result = run([*FLASK, "demo", "mark"], new_database)

    assert result.returncode != 0
    assert "Only an empty database" in result.stderr
    assert start(new_database, "production").returncode == 0


def test_only_the_demo_can_mark_a_database(new_database):
    result = run([*FLASK, "demo", "mark"], new_database, "production")

    assert result.returncode != 0
    assert "APP_ENV=demo" in result.stderr


def test_requests_are_refused_when_the_check_was_skipped(app):
    app.config["ENVIRONMENT"] = "demo"

    for _ in range(2):
        response = app.test_client().get("/")

        assert response.status_code == 503
        assert response.data == b"The app is not ready."


def test_an_unreachable_database_stops_the_start():
    class UnreachableConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = "postgresql://secret-name@127.0.0.1:1/x"

    with pytest.raises(StartupError, match="can't be reached") as error:
        check_database(create_app(UnreachableConfig))

    assert "secret-name" not in str(error.value)
