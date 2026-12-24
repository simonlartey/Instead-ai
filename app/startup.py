"""Checks that stop the app from starting with unsafe settings."""

from config import DEVELOPMENT_SECRET_KEY


START_DATABASE = (
    "docker compose -f infra/compose.yaml up --build --detach --wait"
)


class StartupError(RuntimeError):
    """Raised when the app must not start with its settings."""


def check_settings(config) -> None:
    """Stop unless the settings are safe to start with."""

    _require_postgresql(config)
    _require_secret_key(config)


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
    """Stop a production start with a key that others could know."""

    if not config.get("IS_PRODUCTION"):
        return

    key = (config.get("SECRET_KEY") or "").strip()

    # The example files use values that start with "replace-with-".
    if (
        not key
        or key == DEVELOPMENT_SECRET_KEY
        or key.startswith("replace-with-")
    ):
        raise StartupError(
            "Set SECRET_KEY to a long random value in production."
        )
