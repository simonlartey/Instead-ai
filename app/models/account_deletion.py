from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class AccountDeletion(db.Model):
    """
    An account that was deleted, without anything about the person.

    A backup from before may still have the account. This says which ones
    to delete again. Both columns are needed, because numbers are given
    again after an older backup was restored.
    """

    __tablename__ = "account_deletions"

    # No key to the account, as that is gone.
    user_id: Mapped[int] = mapped_column(
        primary_key=True, autoincrement=False
    )
    account_created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    deleted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
