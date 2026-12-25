"""The routes for the people of a business. Only owners may use them."""

from typing import Any

from flask import g, jsonify, request

from app.businesses.access import current_membership, requires
from app.businesses.members import MemberError
from app.businesses.permissions import Permission, Role
from app.businesses.team import (
    MemberNotFoundError,
    TeamConflictError,
    TeamMember,
    add_to_team,
    change_role,
    list_team,
    remove_from_team,
)
from app.extensions import limiter
from app.routes.api.business_catalog import change_limit
from app.routes.api.businesses import (
    businesses_api_bp,
    describe_business,
    error_response,
    handle_not_found,
    list_choices,
)


ROLE_LABELS = {
    Role.OWNER: "Owner",
    Role.MANAGER: "Manager",
    Role.STAFF: "Staff",
}

businesses_api_bp.register_error_handler(MemberNotFoundError, handle_not_found)


@businesses_api_bp.errorhandler(MemberError)
def handle_invalid_member(error):
    return error_response("invalid_member", str(error), 400)


@businesses_api_bp.errorhandler(TeamConflictError)
def handle_team_conflict(error):
    return error_response("conflict", str(error), 409)


def _describe_member(member: TeamMember) -> dict:
    return {
        "user_id": member.user_id,
        "email": member.email,
        "role": member.role,
        "is_you": member.user_id == g.current_user.id,
    }


def _read(name: str) -> str:
    data: Any = request.get_json(silent=True)
    value = data.get(name) if isinstance(data, dict) else None

    if not isinstance(value, str) or not 0 < len(value) <= 255:
        raise MemberError(f"{name} is missing.")

    return value


def _parse_role(value: str | None) -> Role:
    try:
        return Role(value or "")
    except ValueError as error:
        raise MemberError("Choose a role from the list.") from error


@businesses_api_bp.get("/<int:business_id>/members")
@requires(Permission.MANAGE_TEAM)
def show_team(business_id):
    membership = current_membership()

    return jsonify(
        {
            "business": describe_business(membership),
            "choices": {"roles": list_choices(ROLE_LABELS)},
            "members": [
                _describe_member(member)
                for member in list_team(membership.business)
            ],
        }
    )


@businesses_api_bp.post("/<int:business_id>/members")
@requires(Permission.MANAGE_TEAM)
# The answer tells if an email has an account, so nobody may try many.
@limiter.limit("20 per hour")
@change_limit
def create_member(business_id):
    member, is_new = add_to_team(
        current_membership().business,
        g.current_user.id,
        _read("email"),
        _parse_role(_read("role")),
    )

    return (
        jsonify({"member": _describe_member(member)}),
        201 if is_new else 200,
    )


@businesses_api_bp.put("/<int:business_id>/members/<int:user_id>")
@requires(Permission.MANAGE_TEAM)
@change_limit
def update_member(business_id, user_id):
    """Change a role. `seen_role` is the one that the owner saw."""

    change_role(
        current_membership().business,
        g.current_user.id,
        user_id,
        _parse_role(_read("seen_role")),
        _parse_role(_read("role")),
    )

    return "", 204


@businesses_api_bp.delete("/<int:business_id>/members/<int:user_id>")
@requires(Permission.MANAGE_TEAM)
@change_limit
def delete_member(business_id, user_id):
    remove_from_team(
        current_membership().business,
        g.current_user.id,
        user_id,
        _parse_role(request.args.get("seen_role")),
    )

    return "", 204
