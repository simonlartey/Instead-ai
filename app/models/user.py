from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


class User(db.Model):
    """A registered Instead user."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "NOT is_synthetic OR "
            "(google_sub IS NULL AND password_hash IS NULL)",
            name="ck_users_synthetic_without_sign_in",
        ),
        # So that other tables can refer to the kind of account too.
        UniqueConstraint("id", "is_synthetic", name="uq_users_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )

    display_name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    google_sub: Mapped[str | None] = mapped_column(
        String(255),
        unique=True,
        nullable=True,
        index=True,
    )

    avatar_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    password_hash: Mapped[str | None] = mapped_column(
        String(512),
        nullable=True,
    )

    # Off unless the user turns it on.
    shares_search_text: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default=false(),
    )

    # An invented person. Only demo sign-in can open these accounts.
    is_synthetic: Mapped[bool] = mapped_column(
        nullable=False,
        default=False,
        server_default=false(),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    def set_password(self, password: str) -> None:
        """Hash and store a password."""

        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        """Return whether a password matches the stored hash."""

        if not self.password_hash:
            return False

        return check_password_hash(self.password_hash, password)

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
