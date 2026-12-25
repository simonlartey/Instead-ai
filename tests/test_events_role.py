from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError

from app import create_app
from app.demand.handling import give_up, handle_event, send_again
from app.demand.totals import close_old_days
from app.extensions import db
from app.models import Community, DemandEvent
from tests.conftest import TEST_DATABASE_URL, TestConfig
from tests.demand_helpers import add_demand
from tests.test_demand_api import add_community
from tests.test_deployment_mark import new_database  # noqa: F401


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


def test_the_worker_can_do_its_work_and_nothing_else(app, remove_role):
    result = app.test_cli_runner().invoke(
        args=["demand", "set-up-role", "--name", NAME],
        env={"WORKER_DATABASE_PASSWORD": "secret"},
    )
    assert result.exit_code == 0, result.output

    with app.app_context():
        area = add_community()
        ids = add_demand(area, 1, 2)
        [unknown] = add_demand(area, 3, schema_version=2)

    class WorkerConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = make_url(TEST_DATABASE_URL).set(
            username=NAME, password="secret"
        ).render_as_string(hide_password=False)

    worker = create_app(WorkerConfig)

    with worker.app_context():
        assert {handle_event(item, "test") for item in ids} == {"handled"}
        give_up(unknown, "test")
        assert send_again(timedelta(0)) == 0
        close_old_days()

        for statement in (
            "SELECT email FROM users",
            "SELECT * FROM consumer_requests",
            "SELECT * FROM consent_records",
            "SELECT * FROM demand_person_codes",
            "SELECT latitude FROM communities",
            "UPDATE demand_events SET category = 'other'",
            "DELETE FROM processing_receipts",
            "DELETE FROM event_outbox",
            "DROP TABLE demand_aggregates",
        ):
            with pytest.raises(ProgrammingError, match="denied|must be owner"):
                db.session.execute(text(statement))
            db.session.rollback()

        db.session.remove()
        db.engine.dispose()


@pytest.mark.parametrize("is_synthetic", [False, True])
def test_the_worker_can_close_days_in_a_migrated_database(
    app, remove_role, new_database, is_synthetic  # noqa: F811
):
    """Only migrations add the triggers, which use the worker's rights."""

    class OwnerConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = new_database

    class WorkerConfig(TestConfig):
        SQLALCHEMY_DATABASE_URI = make_url(new_database).set(
            username=NAME, password="secret"
        ).render_as_string(hide_password=False)

    owner = create_app(OwnerConfig)
    result = owner.test_cli_runner().invoke(
        args=["demand", "set-up-role", "--name", NAME],
        env={"WORKER_DATABASE_PASSWORD": "secret"},
    )
    assert result.exit_code == 0, result.output

    with owner.app_context():
        area = add_community(is_synthetic=is_synthetic)
        old = datetime.now(timezone.utc) - timedelta(days=40)
        add_demand(area, 1, is_synthetic=is_synthetic, occurred_at=old)
        [new] = add_demand(area, 2, is_synthetic=is_synthetic)
        db.session.remove()

    worker = create_app(WorkerConfig)

    with worker.app_context():
        assert handle_event(new, "test") == "handled"
        close_old_days()
        db.session.remove()
        db.engine.dispose()

    with owner.app_context():
        assert db.session.scalars(db.select(DemandEvent.id)).all() == [new]
        assert db.session.scalar(db.select(Community.counted_from))
        db.session.remove()
        db.engine.dispose()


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
