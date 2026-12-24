"""Checks that stop the app from starting with unsafe settings."""

from config import DEVELOPMENT_SECRET_KEY


START_DATABASE = (
    "docker compose -f infra/compose.yaml up --build --detach --wait"
)


ENVIRONMENTS = ("development", "test", "demo", "production")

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
    _require_secret_key(config)
    _require_no_outside_calls_in_demo(config)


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
            "Existing SQLite files are not opened or changed."
        )


def _require_secret_key(config) -> None:
    """Stop a public start with a key that others could know."""

    environment = config.get("ENVIRONMENT")

    if environment not in ("demo", "production"):
        return

    key = (config.get("SECRET_KEY") or "").strip()

    # The example files use values that start with "replace-with-".
    if (
        not key
        or key == DEVELOPMENT_SECRET_KEY
        or key.startswith("replace-with-")
    ):
        raise StartupError(
            "Set SECRET_KEY to a long random value in "
            f"{environment}."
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
