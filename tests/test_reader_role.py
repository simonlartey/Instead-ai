import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import ProgrammingError

from app.extensions import db
from app.models import NeedPhrase
from tests.conftest import TEST_DATABASE_URL
from tests.demand_helpers import add_demand
from tests.need_helpers import point
from tests.test_demand_api import add_community


# Not the usual name, because roles belong to the whole server.
ROLE = "instead_reader_for_tests"


def test_the_reader_gets_only_the_rights_it_needs(app):
    result = app.test_cli_runner().invoke(
        args=["needs", "set-up-role", "--name", ROLE],
        env={"READER_DATABASE_PASSWORD": "local"},
    )
    assert result.exit_code == 0, result.output
    engine = create_engine(
        make_url(TEST_DATABASE_URL).set(username=ROLE, password="local")
    )

    try:
        with app.app_context():
            area = add_community("Town", is_synthetic=True)
            [event] = add_demand(area, 1, is_synthetic=True)
            db.session.add(NeedPhrase(event_id=event, text="dinner"))
            db.session.commit()

        with engine.connect() as connection:
            connection.execute(text("SELECT text FROM need_phrases"))
            connection.execute(
                text(
                    "INSERT INTO need_readings "
                    "(event_id, method, asks, needs, excluded) "
                    "VALUES (:id, 'x', 'nothing', '{}', '{}')"
                ),
                {"id": event},
            )
            connection.execute(
                text(
                    "INSERT INTO need_vectors (event_id, method, vector) "
                    "VALUES (:id, 'x', :vector)"
                ),
                {"id": event, "vector": str(point(0))},
            )
            connection.rollback()

            for statement in (
                "SELECT email FROM users",
                "SELECT id FROM demand_events",
                "UPDATE need_phrases SET text = 'x'",
                "DELETE FROM need_readings",
                "DELETE FROM need_vectors",
            ):
                with pytest.raises(
                    ProgrammingError, match="permission denied"
                ):
                    connection.execute(text(statement))
                connection.rollback()
    finally:
        engine.dispose()

        with app.app_context():
            for statement in (f"DROP OWNED BY {ROLE}", f"DROP ROLE {ROLE}"):
                db.session.execute(text(statement))
            db.session.commit()
