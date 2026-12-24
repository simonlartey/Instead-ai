import hashlib
import sqlite3

import pytest

from app import create_app
from app.extensions import db
from app.models import (
    DailyUsage,
    DeploymentMark,
    PlaceTip,
    SavedPlace,
    SearchSample,
    StudentDeal,
    User,
)
from tests.conftest import TestConfig


# An invented file from an earlier version: no is_synthetic, no
# shares_search_text and no weekly_place_usage, but a place name in tips.
OLD_FILE = """
CREATE TABLE alembic_version (version_num VARCHAR(32));
CREATE TABLE users (
    id INTEGER PRIMARY KEY, email VARCHAR(255), display_name VARCHAR(120),
    google_sub VARCHAR(255), avatar_url VARCHAR(500),
    password_hash VARCHAR(255), created_at DATETIME, updated_at DATETIME
);
INSERT INTO users VALUES
    (3, 'kim@example.com', 'Kim Invented', 'google-3', NULL, NULL,
     '2026-07-14 23:30:00', '2026-07-15 01:00:00.250000'),
    (9, 'lou@example.com', 'Lou Invented', NULL, NULL, 'hash',
     '2026-08-01 10:00:00', '2026-08-01 10:00:00');
CREATE TABLE saved_places (
    user_id INTEGER, place_id VARCHAR(255), saved_at DATETIME
);
INSERT INTO saved_places VALUES
    (3, 'place-1', '2026-08-02 10:00:00'),
    (9, 'place-1', '2026-08-02 11:00:00'),
    (5, 'place-2', '2026-08-02 12:00:00');
CREATE TABLE place_tips (
    id INTEGER PRIMARY KEY, place_id VARCHAR(255), place_name VARCHAR(255),
    author_id INTEGER, text VARCHAR(280), status VARCHAR(20),
    created_at DATETIME, reviewed_at DATETIME
);
INSERT INTO place_tips VALUES
    (12, 'place-1', 'Old Name', 3, 'Quiet upstairs', 'approved',
     '2026-08-03 10:00:00', NULL);
CREATE TABLE student_deals (
    id INTEGER PRIMARY KEY, business_name VARCHAR(160), title VARCHAR(160),
    description TEXT, category VARCHAR(20), status VARCHAR(20),
    source VARCHAR(20), discount_text VARCHAR(120),
    location_name VARCHAR(160), redemption_instructions TEXT,
    business_email VARCHAR(255), expires_at DATETIME, is_featured BOOLEAN,
    created_at DATETIME, updated_at DATETIME
);
INSERT INTO student_deals VALUES
    (4, 'Invented Cafe', 'Half off', 'Half off tea', 'food', 'approved',
     'business', '50%', 'Waterville', 'Show ID', 'cafe@example.com',
     '2027-01-01 05:00:00', 1, '2026-08-03 10:00:00',
     '2026-08-03 10:00:00');
CREATE TABLE daily_usage (
    user_id INTEGER, day DATE, action VARCHAR(20), count INTEGER
);
INSERT INTO daily_usage VALUES (3, '2026-08-03', 'search', 7);
CREATE TABLE search_samples (
    id CHAR(32), week DATE, text VARCHAR(200), is_follow_up BOOLEAN
);
INSERT INTO search_samples VALUES
    ('0123456789abcdef0123456789abcdef', '2026-08-03', 'ramen', 0);
"""
PRIVATE = ("example.com", "Invented", "ramen", "Quiet", "place-1")


@pytest.fixture()
def old_file(tmp_path):
    path = tmp_path / "old #1.db"
    change(path, OLD_FILE)

    return path


def change(path, script):
    with sqlite3.connect(path) as connection:
        connection.executescript(script)


def build(environment):
    class ImportConfig(TestConfig):
        ENVIRONMENT = environment
        SECRET_KEY = "a-long-random-value"
        DEMAND_CODE_KEY = "another-long-random-value"

    return create_app(ImportConfig)


@pytest.fixture()
def new_app(database):
    app = build(None)
    yield app

    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def run_import(app, path):
    result = app.test_cli_runner().invoke(args=["import-sqlite", str(path)])

    for private in PRIVATE:
        assert private not in result.output

    return result


def count_users(app):
    with app.app_context():
        return db.session.scalar(db.select(db.func.count(User.id)))


def test_everything_is_copied_and_the_file_stays_as_it_is(new_app, old_file):
    before = hashlib.sha256(old_file.read_bytes()).digest()
    result = run_import(new_app, old_file)

    assert result.exit_code == 0, result.output
    assert set(result.output.splitlines()) == {
        "users: 2",
        "saved_places: 2 (1 skipped, their account no longer exists)",
        "place_tips: 1",
        "student_deals: 1",
        "daily_usage: 1",
        "search_samples: 1",
        "No longer used: place_tips.place_name",
        "Done. The SQLite file was only read.",
    }
    assert hashlib.sha256(old_file.read_bytes()).digest() == before
    assert [path.name for path in old_file.parent.iterdir()] == [
        old_file.name
    ]

    with new_app.app_context():
        kim = db.session.get(User, 3)
        assert (kim.email, kim.google_sub) == ("kim@example.com", "google-3")
        assert kim.is_synthetic is False
        assert kim.shares_search_text is False
        # 23:30 UTC, on any computer.
        assert kim.created_at.timestamp() == 1784071800
        assert db.session.get(SavedPlace, (9, "place-1")) is not None
        assert db.session.get(PlaceTip, 12).author_id == 3
        assert db.session.get(StudentDeal, 4).is_featured is True
        assert db.session.scalar(db.select(DailyUsage.count)) == 7
        assert db.session.scalar(db.select(SearchSample.is_follow_up)) is (
            False
        )


def test_new_rows_come_after_the_copied_ones(new_app, old_file):
    run_import(new_app, old_file)

    with new_app.app_context():
        user = User(email="new@example.com", display_name="New")
        db.session.add(user)
        db.session.flush()
        tip = PlaceTip(place_id="p", author_id=user.id, text="A new tip")
        db.session.add(tip)
        db.session.commit()

        assert (user.id, tip.id) == (10, 13)


def test_a_second_copy_is_refused(new_app, old_file):
    run_import(new_app, old_file)
    result = run_import(new_app, old_file)

    assert result.exit_code != 0
    assert "already has data in users" in result.output
    assert count_users(new_app) == 2


@pytest.mark.parametrize("environment", ("demo", "production"))
def test_only_development_can_copy(database, old_file, environment):
    app = build(environment)
    result = run_import(app, old_file)

    assert result.exit_code != 0
    assert "only for development" in result.output
    assert count_users(app) == 0


def test_a_demo_database_is_refused(new_app, old_file):
    with new_app.app_context():
        db.session.add(DeploymentMark())
        db.session.commit()

    result = run_import(new_app, old_file)

    assert result.exit_code != 0
    assert "belongs to the demo" in result.output
    assert count_users(new_app) == 0


@pytest.mark.parametrize(
    ("script", "message"),
    (
        (
            "UPDATE student_deals SET category = 'ramen'",
            "A row in student_deals can't be copied",
        ),
        (
            "UPDATE place_tips SET text = NULL",
            "A row in place_tips can't be copied",
        ),
        (
            "UPDATE place_tips SET text = printf('%.300c', 'a')",
            "place_tips.text is longer than 280",
        ),
        ("DROP TABLE users", "no accounts table"),
    ),
)
def test_one_bad_row_copies_nothing(new_app, old_file, script, message):
    change(old_file, script)
    result = run_import(new_app, old_file)

    assert result.exit_code != 0
    assert message in result.output
    assert count_users(new_app) == 0


def test_another_kind_of_file_is_refused(new_app, tmp_path):
    path = tmp_path / "notes.db"
    path.write_text("These are only notes. " * 50)
    result = run_import(new_app, path)

    assert result.exit_code != 0
    assert "not an SQLite database" in result.output
