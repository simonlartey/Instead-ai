from unittest.mock import Mock

import pytest
from redis import ConnectionError as RedisConnectionError

from app import create_app
from app.startup import StartupError
from tests.conftest import TestConfig


class StoppedDatabaseConfig(TestConfig):
    SQLALCHEMY_DATABASE_URI = "postgresql://secret-name@127.0.0.1:1/x"


def test_a_working_app_is_ready(client):
    for path, status in (("live", "ok"), ("ready", "ready")):
        response = client.get(f"/health/{path}")

        assert response.status_code == 200
        assert response.get_json() == {"status": status}
        assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("was_checked", (True, False))
def test_a_stopped_database_is_not_ready(was_checked, caplog):
    app = create_app(StoppedDatabaseConfig)
    app.extensions["database_is_checked"] = was_checked
    client = app.test_client()

    with client.session_transaction() as session:
        session["user_id"] = 1

    response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.get_json() == {"status": "not ready"}
    assert "Not ready" in caplog.text
    assert "secret-name" not in caplog.text
    assert client.get("/health/live").status_code == 200


def test_a_stopped_redis_is_said_and_does_not_stop_the_app(app, client):
    redis = Mock()
    app.extensions["redis"] = redis

    assert client.get("/health/ready").status_code == 200

    redis.ping.side_effect = RedisConnectionError("secret-name")
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ready", "without": "redis"}
    assert b"secret-name" not in response.data


def test_a_wrong_database_is_not_ready(app, client):
    app.config["ENVIRONMENT"] = "demo"

    assert client.get("/health/ready").status_code == 503


def test_redis_needs_a_redis_address():
    class WrongConfig(TestConfig):
        REDIS_URL = "http://secret-name"

    with pytest.raises(StartupError, match="REDIS_URL") as error:
        create_app(WrongConfig)

    assert "secret-name" not in str(error.value)
