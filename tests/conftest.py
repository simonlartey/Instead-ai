import os

import pytest

from app import create_app
from app.extensions import db
from app.models import User


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret-key"
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "TEST_DATABASE_URL",
        "sqlite:///:memory:",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False


@pytest.fixture()
def app():
    app = create_app(TestConfig)

    with app.app_context():
        db.create_all()

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()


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
