import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import DBAPIError

from app.extensions import db
from app.models import Community
from tests.test_deployment_mark import FLASK, new_database, run, start  # noqa: F401


ADD = (
    "community",
    "add",
    "Riverton, ME",
    "--latitude",
    "44.5",
    "--longitude",
    "-69.6",
)


def test_an_area_is_added_once(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=[*ADD, "--radius-km", "20"])

    assert result.exit_code == 0, result.output
    assert "Area added: Riverton, ME." in result.output

    result = runner.invoke(args=ADD)

    assert result.exit_code == 1
    assert "already exists" in result.output

    with app.app_context():
        area = db.session.scalars(select(Community)).one()

        assert area.is_synthetic is False
        assert area.minimum_group_size == 11
        assert area.radius_km == 20


@pytest.mark.parametrize(
    "options",
    (
        ("--time-zone", "Mars/Base"),
        ("--minimum-group", "5"),
        ("--radius-km", "0"),
        ("--latitude", "91"),
    ),
)
def test_wrong_values_are_refused(app, options):
    result = app.test_cli_runner().invoke(args=[*ADD, *options])

    assert result.exit_code != 0

    with app.app_context():
        assert db.session.scalar(select(Community)) is None


def test_a_demo_holds_only_invented_areas(new_database):  # noqa: F811
    result = run([*FLASK, "demo", "mark"], new_database)
    assert result.returncode == 0, result.stderr

    for _ in range(2):
        result = run([*FLASK, "demo", "seed"], new_database)
        assert result.returncode == 0, result.stderr

    result = run([*FLASK, *ADD], new_database)
    assert result.returncode == 1
    assert "only invented areas" in result.stderr

    engine = create_engine(new_database)

    with engine.connect() as connection:
        assert connection.scalars(
            text("SELECT is_synthetic FROM communities")
        ).all() == [True]

    with pytest.raises(DBAPIError, match="only invented areas"):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE communities SET is_synthetic = false, "
                    "minimum_group_size = 11"
                )
            )

    # The app also checks when it starts, in case the rule is missing.
    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE communities DISABLE TRIGGER USER")
        )
        connection.execute(text("DELETE FROM businesses"))
        connection.execute(
            text(
                "UPDATE communities SET is_synthetic = false, "
                "minimum_group_size = 11"
            )
        )
    engine.dispose()

    result = start(new_database, "demo")
    assert result.returncode == 3
    assert "live community" in result.stderr
