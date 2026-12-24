from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, SmallInteger, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db


class DeploymentMark(db.Model):
    """
    Says that a database belongs to the demo.

    There is at most one row. Triggers in the migration stop it from
    being changed or removed.
    """

    __tablename__ = "deployment_mark"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_deployment_mark_one_row"),
        CheckConstraint("mark = 'demo'", name="ck_deployment_mark_demo"),
    )

    id: Mapped[int] = mapped_column(
        SmallInteger,
        primary_key=True,
        autoincrement=False,
        default=1,
    )

    mark: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="demo",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
