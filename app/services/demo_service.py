from sqlalchemy import exists, select

from app.extensions import db
from app.models import DeploymentMark


class DemoError(ValueError):
    """Raised when a demo command must not run."""


def mark_database_as_demo() -> bool:
    """Mark an empty database for good. Return False if already marked."""

    if db.session.get(DeploymentMark, 1) is not None:
        return False

    for table in db.metadata.sorted_tables:
        if db.session.scalar(select(exists().select_from(table))):
            raise DemoError(
                "Only an empty database can become a demo. "
                f"This one has data in {table.name}."
            )

    db.session.add(DeploymentMark())
    db.session.commit()

    return True
