from sqlalchemy import exists, select

from app.catalog.demo import add_demo_catalog
from app.extensions import db
from app.models import Community, DeploymentMark, User


# The .invalid ending can never belong to a real mailbox.
DEMO_PEOPLE = (
    ("ada.example@demo.invalid", "Ada Example"),
    ("ben.sample@demo.invalid", "Ben Sample"),
    ("cleo.demo@demo.invalid", "Cleo Demo"),
)

# Around the location that the dashboard starts with.
DEMO_COMMUNITY = {
    "name": "Waterville, ME (invented data)",
    "latitude": 44.552,
    "longitude": -69.6317,
    "radius_km": 15,
    "time_zone": "America/New_York",
    "minimum_group_size": 5,
}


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


def add_demo_people() -> int:
    """Add the invented people that are missing. Return how many."""

    emails = [email for email, _ in DEMO_PEOPLE]
    existing = {
        user.email: user
        for user in db.session.scalars(
            select(User).where(User.email.in_(emails))
        )
    }

    if any(not user.is_synthetic for user in existing.values()):
        raise DemoError("A real account uses the email of a demo person.")

    missing = [
        User(email=email, display_name=name, is_synthetic=True)
        for email, name in DEMO_PEOPLE
        if email not in existing
    ]
    db.session.add_all(missing)
    db.session.commit()

    return len(missing)


def add_demo_community() -> int:
    """
    Add the invented community and its catalog, or what is missing.

    Return how many businesses are new.
    """

    community = db.session.scalar(
        select(Community).filter_by(name=DEMO_COMMUNITY["name"])
    )

    if community is None:
        community = Community(**DEMO_COMMUNITY, is_synthetic=True)
        db.session.add(community)
        db.session.flush()

    try:
        return add_demo_catalog(community)
    except ValueError as error:
        raise DemoError(str(error)) from error


def list_demo_people() -> list[User]:
    return list(
        db.session.scalars(
            select(User).where(User.is_synthetic).order_by(User.id)
        )
    )
