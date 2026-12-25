import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

DEVELOPMENT_SECRET_KEY = "dev-only-change-before-production"
DEVELOPMENT_DEMAND_CODE_KEY = "dev-only-demand-code-key"


class Config:
    """Base application configuration."""

    # development, test, demo or production. FLASK_ENV still works.
    APP_ENV = os.environ.get("APP_ENV", "").strip().lower()
    FLASK_ENV = os.environ.get("FLASK_ENV", "").strip().lower()
    ENVIRONMENT = APP_ENV or FLASK_ENV or None

    # Works only in development and demo.
    DEMO_SIGN_IN = os.environ.get("DEMO_SIGN_IN", "").strip() == "1"

    SECRET_KEY = os.environ.get(
        "SECRET_KEY",
        DEVELOPMENT_SECRET_KEY,
    )

    # Makes the codes that stand for people in demand events. If it
    # changes, older events can't be found when consent is withdrawn.
    DEMAND_CODE_KEY = os.environ.get(
        "DEMAND_CODE_KEY",
        DEVELOPMENT_DEMAND_CODE_KEY,
    )

    GOOGLE_OAUTH_CLIENT_ID = os.environ.get(
        "GOOGLE_OAUTH_CLIENT_ID",
    )

    GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get(
        "GOOGLE_OAUTH_CLIENT_SECRET",
    )

    PLACES_PROVIDER = os.environ.get(
        "PLACES_PROVIDER",
        "mock",
    ).strip().lower()

    ASSISTANT_PROVIDER = os.environ.get(
        "ASSISTANT_PROVIDER",
        "fake",
    ).strip().lower()

    OPENAI_API_KEY = os.environ.get(
        "OPENAI_API_KEY",
    )

    ASSISTANT_MODEL = os.environ.get(
        "ASSISTANT_MODEL",
    )

    PLACES_API_KEY = os.environ.get(
        "PLACES_API_KEY",
    )

    MAPS_JAVASCRIPT_API_KEY = os.environ.get(
        "MAPS_JAVASCRIPT_API_KEY",
    )

    GOOGLE_MAP_ID = os.environ.get(
        "GOOGLE_MAP_ID",
    )

    PLACES_REQUEST_TIMEOUT_SECONDS = float(
        os.environ.get(
            "PLACES_REQUEST_TIMEOUT_SECONDS",
            "10",
        )
    )

    SEARCH_RATE_LIMIT = os.environ.get(
        "SEARCH_RATE_LIMIT",
        "10 per minute;100 per day",
    )

    DISCOVERY_RATE_LIMIT = os.environ.get(
        "DISCOVERY_RATE_LIMIT",
        "30 per hour",
    )

    DISCOVERY_PHOTO_RATE_LIMIT = os.environ.get(
        "DISCOVERY_PHOTO_RATE_LIMIT",
        "20 per hour",
    )

    PHOTO_RATE_LIMIT = os.environ.get(
        "PHOTO_RATE_LIMIT",
        "300 per hour",
    )

    SAVED_PLACES_RATE_LIMIT = os.environ.get(
        "SAVED_PLACES_RATE_LIMIT",
        "30 per hour",
    )

    SAVED_PLACES_LIVE_RATE_LIMIT = os.environ.get(
        "SAVED_PLACES_LIVE_RATE_LIMIT",
        "90 per hour",
    )

    DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace(
            "postgres://",
            "postgresql://",
            1,
        )

    SQLALCHEMY_DATABASE_URI = DATABASE_URL
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Replace connections that a database restart has closed.
        "pool_pre_ping": True,
        "connect_args": {"connect_timeout": 5},
    }

    # How many processes gunicorn starts. It reads the same variable.
    WEB_CONCURRENCY = int(os.environ.get("WEB_CONCURRENCY", "1"))

    # Optional for one process. Holds the counts of the request limits.
    REDIS_URL = os.environ.get("REDIS_URL", "").strip()

    # Optional. Without it, /metrics does not exist.
    METRICS_TOKEN = os.environ.get("METRICS_TOKEN", "").strip()

    # Optional. The Go service that counts finished searches.
    EVENTS_SERVICE_URL = os.environ.get("EVENTS_SERVICE_URL", "").strip()
    EVENTS_SERVICE_SECRET = os.environ.get(
        "EVENTS_SERVICE_SECRET", ""
    ).strip()

    # Catalog information that was confirmed longer ago is not known.
    CATALOG_FRESH_DAYS = int(os.environ.get("CATALOG_FRESH_DAYS", "90"))

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    # A demo on this computer has no HTTPS, so it can opt out.
    SESSION_COOKIE_SECURE = ENVIRONMENT == "production" or (
        ENVIRONMENT == "demo"
        and os.environ.get("DEMO_OVER_HTTP") != "1"
    )

    # Accounts that may open the usage dashboard. Kept separate from
    # ADMIN_EMAILS so deal moderators cannot see usage data.
    USAGE_VIEWER_EMAILS = frozenset(
        email.strip().lower()
        for email in os.environ.get(
            "USAGE_VIEWER_EMAILS",
            "",
        ).split(",")
        if email.strip()
    )

    USAGE_TIME_ZONE = os.environ.get(
        "USAGE_TIME_ZONE",
        "America/New_York",
    )

    # Only accounts with this email domain may write tips.
    TIP_EMAIL_DOMAIN = os.environ.get(
        "TIP_EMAIL_DOMAIN",
        "colby.edu",
    ).strip().lower()

    ADMIN_EMAILS = frozenset(
        email.strip().lower()
        for email in os.environ.get(
            "ADMIN_EMAILS",
            "",
        ).split(",")
        if email.strip()
    )
