"""The one place that says what each role may do."""

from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    MANAGER = "manager"
    STAFF = "staff"


class Permission(StrEnum):
    EDIT_CATALOG = "edit_catalog"
    MANAGE_OFFERS = "manage_offers"
    MANAGE_TEAM = "manage_team"
    SEE_OPPORTUNITIES = "see_opportunities"


# What is not listed is not allowed.
_ALLOWED: dict[Role, frozenset[Permission]] = {
    Role.OWNER: frozenset(
        {
            Permission.EDIT_CATALOG,
            Permission.MANAGE_OFFERS,
            Permission.MANAGE_TEAM,
            Permission.SEE_OPPORTUNITIES,
        }
    ),
    Role.MANAGER: frozenset(
        {
            Permission.EDIT_CATALOG,
            Permission.MANAGE_OFFERS,
            Permission.SEE_OPPORTUNITIES,
        }
    ),
    # Staff will redeem offers, which don't exist yet.
    Role.STAFF: frozenset(),
}


def list_permissions(role: str) -> frozenset[Permission]:
    """An unknown role may do nothing."""

    return next(
        (allowed for known, allowed in _ALLOWED.items() if known == role),
        frozenset(),
    )
