from collections.abc import Mapping
from uuid import UUID

from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.businesses.access import (
    NotSignedInError,
    check_access,
    current_membership,
    requires,
)
from app.businesses.isolation import leave_business
from app.businesses.members import (
    BusinessNotFoundError,
    Membership,
    list_memberships,
)
from app.businesses.permissions import Permission, list_permissions
from app.businesses.workspaces import (
    find_last_business,
    remember_workspace,
)
from app.demand.choices import CATEGORY_LABELS, Category, TimeWindow
from app.demand.models import ANY_TIME, Community
from app.demand.report import TIME_LABELS
from app.extensions import db, limiter
from app.opportunities.reading import (
    LARGEST_PAGE,
    PAGE_SIZE,
    CursorError,
    Filters,
    OpportunityNotFoundError,
    read_opportunity,
    read_page,
)


businesses_api_bp = Blueprint(
    "businesses_api", __name__, url_prefix="/api/v1/businesses"
)
my_businesses_api_bp = Blueprint(
    "my_businesses_api", __name__, url_prefix="/api/v1/me"
)

# The limit comes first, so that guessing IDs is slow too.
limiter.limit("120 per minute")(businesses_api_bp)
businesses_api_bp.before_request(check_access)
businesses_api_bp.teardown_request(leave_business)


def error_response(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


@businesses_api_bp.errorhandler(NotSignedInError)
def handle_not_signed_in(error):
    return error_response("authentication_required", "You must sign in.", 401)


@businesses_api_bp.errorhandler(BusinessNotFoundError)
@businesses_api_bp.errorhandler(OpportunityNotFoundError)
def handle_not_found(error):
    """Say the same for "not yours" and "does not exist"."""

    return error_response("not_found", "This does not exist.", 404)


@businesses_api_bp.errorhandler(CursorError)
def handle_changed_list(error):
    return error_response("list_changed", str(error), 409)


@businesses_api_bp.errorhandler(ValueError)
def handle_invalid_choice(error):
    return error_response(
        "invalid_choice", "Choose one of the known values.", 400
    )


@businesses_api_bp.after_request
@my_businesses_api_bp.after_request
def never_store(response):
    """No browser or proxy may keep this for another person."""

    response.headers["Cache-Control"] = "private, no-store"

    return response


def describe_business(membership: Membership) -> dict:
    return {
        "id": membership.business.id,
        "name": membership.business.name,
        "is_synthetic": membership.business.is_synthetic,
        "role": membership.role,
    }


def list_choices(labels: Mapping[str, str]) -> list[dict]:
    """Return a list, because JSON objects lose their order."""

    return [
        {"value": value, "label": label} for value, label in labels.items()
    ]


@my_businesses_api_bp.get("/businesses")
@api_login_required
def show_my_businesses():
    return jsonify(
        {
            "businesses": [
                {
                    **describe_business(membership),
                    "permissions": sorted(list_permissions(membership.role)),
                }
                for membership in list_memberships(g.current_user.id)
            ],
            "last_business_id": find_last_business(g.current_user.id),
            "account": {
                "name": g.current_user.display_name,
                "email": g.current_user.email,
            },
        }
    )


@my_businesses_api_bp.put("/workspace")
@api_login_required
@limiter.limit("60 per minute")
def change_workspace():
    """Remember where the person is. It opens nothing by itself."""

    data = request.get_json(silent=True)
    business_id = data.get("business_id", "") if isinstance(data, dict) else ""

    # True counts as 1 in Python.
    if business_id is not None and type(business_id) is not int:
        return error_response(
            "invalid_request", "Name a business, or null.", 400
        )

    try:
        remember_workspace(g.current_user.id, business_id)
    except BusinessNotFoundError as error:
        return handle_not_found(error)

    return "", 204


@businesses_api_bp.get("/<int:business_id>/opportunities")
@requires(Permission.SEE_OPPORTUNITIES)
def show_opportunities(business_id):
    """Return what is missing in the area of this business."""

    membership = current_membership()
    values = request.args
    category = values.get("category")
    window = values.get("time_window")
    cursor = values.get("cursor")
    limit = int(values.get("limit", PAGE_SIZE))

    if not 1 <= limit <= LARGEST_PAGE:
        raise ValueError

    return jsonify(
        {
            "business": describe_business(membership),
            "choices": {
                "categories": list_choices(CATEGORY_LABELS),
                "time_windows": list_choices(TIME_LABELS),
            },
            **read_page(
                db.session.get_one(
                    Community, membership.business.community_id
                ),
                Filters(
                    Category(category) if category else None,
                    (
                        window
                        if not window or window == ANY_TIME
                        else TimeWindow(window)
                    )
                    or None,
                ),
                UUID(cursor) if cursor else None,
                limit,
            ),
        }
    )


@businesses_api_bp.get("/<int:business_id>/opportunities/<uuid:need_id>")
@requires(Permission.SEE_OPPORTUNITIES)
def show_opportunity(business_id, need_id):
    membership = current_membership()

    return jsonify(
        {
            "business": describe_business(membership),
            **read_opportunity(membership.business, need_id),
        }
    )
