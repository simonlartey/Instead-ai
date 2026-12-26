from flask import Blueprint, current_app, jsonify
from redis import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.startup import StartupError, check_database


health_bp = Blueprint("health", __name__, url_prefix="/health")


@health_bp.get("/live")
def live():
    """Say that the process answers. Nothing else is checked."""

    return _answer("ok", 200)


@health_bp.get("/ready")
def ready():
    """Say whether requests can be served, without saying why not."""

    try:
        if not current_app.extensions.get("database_is_checked"):
            check_database(current_app._get_current_object())

        db.session.execute(text("SELECT 1"))
    except (StartupError, SQLAlchemyError) as error:
        current_app.logger.error(
            "Not ready: %s", type(error).__name__
        )

        return _answer("not ready", 503)

    # The app goes on without Redis, so nobody has to stop using it.
    try:
        if redis := current_app.extensions.get("redis"):
            redis.ping()
    except RedisError as error:
        current_app.logger.error(
            "Ready without Redis: %s", type(error).__name__
        )

        return _answer("ready", 200, without="redis")

    return _answer("ready", 200)


def _answer(status: str, code: int, **details: str):
    response = jsonify({"status": status, **details})
    response.headers["Cache-Control"] = "no-store"

    return response, code
