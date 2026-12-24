from flask import g
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models."""


db = SQLAlchemy(model_class=Base)
migrate = Migrate()


def rate_limit_key() -> str:
    """Count requests per signed-in user, or per IP address."""

    user = g.get("current_user")

    if user is not None:
        return f"user:{user.id}"

    return f"ip:{get_remote_address()}"


# Counts live in process memory, so the app must run as one process.
limiter = Limiter(
    key_func=rate_limit_key,
    storage_uri="memory://",
)
