"""Checks that stop the app from starting with unsafe settings."""

from flask import Flask, current_app
from sqlalchemy import exists, inspect, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from app.extensions import db
from app.models import Community, DeploymentMark
from config import DEVELOPMENT_DEMAND_CODE_KEY, DEVELOPMENT_SECRET_KEY


START_DATABASE = (
    "docker compose -f infra/compose.yaml up --build --detach --wait"
)


ENVIRONMENTS = ("development", "test", "demo", "production")

# The only ones where someone can sign in as an invented person.
DEMO_ENVIRONMENTS = ("development", "demo")

# The demo makes no outside calls, so it must not hold any of these.
OUTSIDE_KEYS = (
    "GOOGLE_OAUTH_CLIENT_ID",
    "GOOGLE_OAUTH_CLIENT_SECRET",
    "PLACES_API_KEY",
    "MAPS_JAVASCRIPT_API_KEY",
    "GOOGLE_MAP_ID",
    "OPENAI_API_KEY",
)


class StartupError(RuntimeError):
    """Raised when the app must not start with its settings."""


def check_settings(config) -> None:
    """Stop unless the settings are safe to start with."""

    _require_known_environment(config)
    _require_postgresql(config)
    _require_redis_address(config)
    _require_secret_keys(config)
    _require_events_service(config)
    _require_a_strong_metrics_token(config)
    _require_no_outside_calls_in_demo(config)

    if config.get("CATALOG_FRESH_DAYS", 90) < 1:
        raise StartupError("CATALOG_FRESH_DAYS must be 1 or more.")


def _require_known_environment(config) -> None:
    environment = config.get("ENVIRONMENT")

    if environment is not None and environment not in ENVIRONMENTS:
        raise StartupError(
            f"Set APP_ENV to one of: {', '.join(ENVIRONMENTS)}."
        )

    app_env = config.get("APP_ENV")
    flask_env = config.get("FLASK_ENV")

    if app_env and flask_env and app_env != flask_env:
        raise StartupError(
            "APP_ENV and FLASK_ENV disagree. Set only APP_ENV."
        )


def _require_postgresql(config) -> None:
    url = config.get("SQLALCHEMY_DATABASE_URI") or ""

    if not url:
        raise StartupError(
            "DATABASE_URL is not set. Start a local database with:\n"
            f"  {START_DATABASE}\n"
            "Then copy DATABASE_URL from .env.example into .env."
        )

    # The address is not repeated, because it can hold a password.
    if not url.startswith(("postgresql://", "postgresql+")):
        raise StartupError(
            "DATABASE_URL must be a PostgreSQL address. "
            "To copy an SQLite file into it, see docs/development.md."
        )


def _require_redis_address(config) -> None:
    url = config.get("REDIS_URL")

    if url and not url.startswith(("redis://", "rediss://")):
        raise StartupError("REDIS_URL must start with redis:// or rediss://.")

    # Without it, each process would allow the whole limit.
    if config.get("WEB_CONCURRENCY", 1) > 1 and not url:
        raise StartupError("Set REDIS_URL, or WEB_CONCURRENCY to 1.")


def _require_secret_keys(config) -> None:
    """Stop a public start with keys that others could know."""

    environment = config.get("ENVIRONMENT")

    if environment not in ("demo", "production"):
        return

    keys = {
        name: (config.get(name) or "").strip()
        for name in ("SECRET_KEY", "DEMAND_CODE_KEY")
    }

    for name, key in keys.items():
        # The example files use values that start with "replace-with-".
        if (
            not key
            or key in (DEVELOPMENT_SECRET_KEY, DEVELOPMENT_DEMAND_CODE_KEY)
            or key.startswith("replace-with-")
        ):
            raise StartupError(
                f"Set {name} to a long random value in {environment}."
            )

    if keys["SECRET_KEY"] == keys["DEMAND_CODE_KEY"]:
        raise StartupError(
            "SECRET_KEY and DEMAND_CODE_KEY must be different."
        )


def _require_events_service(config) -> None:
    url = config.get("EVENTS_SERVICE_URL")

    if not url:
        return

    if not url.startswith(("http://", "https://")):
        raise StartupError(
            "EVENTS_SERVICE_URL must start with http:// or https://."
        )

    secret = config.get("EVENTS_SERVICE_SECRET") or ""

    # The Go service has the same rule.
    if len(secret) < 32 or secret.startswith("replace-with-"):
        raise StartupError(
            "Set EVENTS_SERVICE_SECRET to a random value of at least "
            "32 characters."
        )

    if secret in (config.get("SECRET_KEY"), config.get("DEMAND_CODE_KEY")):
        raise StartupError(
            "EVENTS_SERVICE_SECRET must differ from the other keys."
        )


def _require_a_strong_metrics_token(config) -> None:
    token = config.get("METRICS_TOKEN") or ""

    if token and len(token) < 32:
        raise StartupError(
            "Set METRICS_TOKEN to a random value of at least 32 characters, "
            "or remove it."
        )


def _require_no_outside_calls_in_demo(config) -> None:
    if config.get("ENVIRONMENT") != "demo":
        return

    present = [name for name in OUTSIDE_KEYS if config.get(name)]

    if present:
        raise StartupError(
            f"Remove these keys from the demo: {', '.join(present)}."
        )

    if (
        config.get("PLACES_PROVIDER", "mock") != "mock"
        or config.get("ASSISTANT_PROVIDER", "fake") != "fake"
    ):
        raise StartupError(
            "The demo needs PLACES_PROVIDER=mock and "
            "ASSISTANT_PROVIDER=fake."
        )


def allows_demo_sign_in(config) -> bool:
    return (
        config.get("DEMO_SIGN_IN") is True
        and config.get("ENVIRONMENT") in DEMO_ENVIRONMENTS
    )


def check_database(app: Flask) -> None:
    """Stop unless the database belongs to this environment."""

    try:
        with app.app_context(), db.engine.connect() as connection:
            is_marked = inspect(connection).has_table(
                DeploymentMark.__tablename__
            ) and bool(connection.scalar(select(DeploymentMark.mark)))
            has_live_community = (
                is_marked
                and inspect(connection).has_table(Community.__tablename__)
                and connection.scalar(
                    select(
                        exists().where(Community.is_synthetic.is_(False))
                    )
                )
            )
    except OperationalError as error:
        raise StartupError(
            "The database can't be reached. Start a local one with:\n"
            f"  {START_DATABASE}"
        ) from error

    is_demo = app.config.get("ENVIRONMENT") == "demo"

    if is_demo and not is_marked:
        raise StartupError(
            "This database is not marked as a demo. For a new, empty "
            "one, run: python -m flask --app run.py demo mark"
        )

    if is_marked and not is_demo:
        raise StartupError(
            "This database belongs to the demo. Use another one."
        )

    if has_live_community:
        raise StartupError("A demo can't hold a live community.")

    app.extensions["database_is_checked"] = True


def require_checked_database():
    """
    Refuse requests until the database was checked once.

    run.py checks when the app starts. This also covers any other way
    of starting it, such as "flask run".
    """

    if current_app.extensions.get("database_is_checked"):
        return None

    try:
        check_database(current_app._get_current_object())
    except (StartupError, SQLAlchemyError) as error:
        current_app.logger.error(
            "The database check failed: %s",
            error if isinstance(error, StartupError) else type(error).__name__,
        )
        return "The app is not ready.", 503

    return None
