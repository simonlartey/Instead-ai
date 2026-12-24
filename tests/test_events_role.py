import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError

from app.extensions import db
from tests.conftest import TEST_DATABASE_URL


# Not the usual name, because roles belong to the whole server.
NAME = "instead_events_for_tests"
COMMAND = ("events", "set-up-role", "--name")


@pytest.fixture()
def remove_role(app):
    yield

    with app.app_context():
        for statement in (f"DROP OWNED BY {NAME}", f"DROP ROLE {NAME}"):
            db.session.execute(text(statement))
        db.session.commit()


def test_the_service_gets_only_the_rights_it_needs(app, remove_role):
    runner = app.test_cli_runner()

    for password in ("first", "it's \"second\""):
        result = runner.invoke(
            args=[*COMMAND, NAME],
            env={"EVENTS_DATABASE_PASSWORD": password},
        )
        assert result.exit_code == 0, result.output
        assert password not in result.output

    engine = create_engine(
        make_url(TEST_DATABASE_URL).set(username=NAME, password=password)
    )

    with engine.connect() as connection:
        connection.execute(text("SELECT code FROM demand_person_codes"))
        connection.rollback()

        for statement in (
            "SELECT email FROM users",
            "SELECT person_code FROM demand_events",
            "DELETE FROM demand_events",
            "CREATE TABLE extra (id integer)",
        ):
            with pytest.raises(ProgrammingError, match="permission denied"):
                connection.execute(text(statement))
            connection.rollback()

    engine.dispose()


def test_an_owner_does_not_become_a_service_role(app):
    owner = make_url(TEST_DATABASE_URL).username
    result = app.test_cli_runner().invoke(
        args=[*COMMAND, owner],
        env={"EVENTS_DATABASE_PASSWORD": "changed"},
    )

    assert result.exit_code == 1
    assert "not a role for a service" in result.output


def test_an_empty_password_is_refused(app):
    result = app.test_cli_runner().invoke(
        args=[*COMMAND, NAME], env={"EVENTS_DATABASE_PASSWORD": " "}
    )

    assert result.exit_code == 1
    assert "empty" in result.output
