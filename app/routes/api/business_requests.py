"""Asking for a business.

What a person sends never names a role or an owner. The person comes
from the session, and only the approval of an admin adds an owner.
"""

from datetime import datetime, timezone
from typing import Any

from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.businesses.catalog_schemas import CatalogValidationError
from app.businesses.models import BusinessRequest
from app.businesses.request_review import WrongCodeError, enter_code
from app.businesses.requests import (
    RequestConflictError,
    RequestNotFoundError,
    ask_to_claim,
    ask_to_register,
    can_enter_code,
    find_matches,
    list_own,
    withdraw,
)
from app.extensions import limiter
from app.offers.schemas import (
    LARGEST_ID,
    OfferValidationError,
    read_id,
    read_number,
    read_text,
)
from app.routes.api.businesses import error_response, never_store


business_requests_api_bp = Blueprint(
    "business_requests_api",
    __name__,
    url_prefix="/api/v1/me/business-requests",
)

LONGEST_NAME = 120
LONGEST_ADDRESS = 200
LONGEST_MESSAGE = 500


def handle_invalid(error):
    return error_response("invalid_request", str(error), 400)


def handle_conflict(error):
    return error_response("conflict", str(error), 409)


def handle_missing(error):
    """Also for a request that exists, but is of somebody else."""

    return error_response("not_found", "This does not exist.", 404)


def handle_errors(blueprint: Blueprint) -> None:
    blueprint.after_request(never_store)

    for error, handler in (
        (OfferValidationError, handle_invalid),
        (CatalogValidationError, handle_invalid),
        (RequestConflictError, handle_conflict),
        (RequestNotFoundError, handle_missing),
    ):
        blueprint.register_error_handler(error, handler)


handle_errors(business_requests_api_bp)


@business_requests_api_bp.errorhandler(WrongCodeError)
def handle_wrong_code(error):
    return error_response("wrong_code", str(error), 400)


def describe_request(item: BusinessRequest) -> dict:
    """For the person who asked. It does not say who decides."""

    return {
        "id": item.id,
        "name": item.name,
        "address": item.address,
        "is_new": item.is_new,
        "state": item.state,
        "can_enter_code": can_enter_code(item, datetime.now(timezone.utc)),
        "reason": item.reason,
        # Where the portal opens. Until then there is nothing to open.
        "business_id": item.business_id if item.state == "approved" else None,
        "created_at": item.created_at.isoformat(),
    }


@business_requests_api_bp.get("")
@api_login_required
def show_own_requests():
    return jsonify(
        {
            "requests": [
                describe_request(item) for item in list_own(g.current_user.id)
            ]
        }
    )


@business_requests_api_bp.get("/matches")
@api_login_required
@limiter.limit("30 per minute")
def show_matches():
    """Businesses with this name. Anybody can see them in the area too."""

    name = read_text(request.args, "name", LONGEST_NAME)
    area = request.args.get("community_id", type=int) or 0

    if not 0 < area <= LARGEST_ID:
        raise OfferValidationError("community_id is missing.")

    return jsonify(
        {
            "businesses": [
                {
                    "id": business.id,
                    "name": business.name,
                    "has_owner": has_owner,
                }
                for business, has_owner in find_matches(
                    g.current_user, area, name
                )
            ]
        }
    )


@business_requests_api_bp.post("")
@api_login_required
@limiter.limit("10 per hour")
def create_request():
    """With a business_id it is a claim, and otherwise a new business."""

    data = read_body()
    request_id = read_id(data, "request_id")
    message = (
        read_text(data, "message", LONGEST_MESSAGE)
        if data.get("message")
        else None
    )

    if data.get("business_id") is not None:
        item, is_new = ask_to_claim(
            g.current_user,
            request_id,
            read_number(data, "business_id", 1, LARGEST_ID),
            message,
        )
    else:
        item, is_new = ask_to_register(
            g.current_user,
            request_id,
            read_number(data, "community_id", 1, LARGEST_ID),
            read_text(data, "name", LONGEST_NAME),
            read_text(data, "address", LONGEST_ADDRESS),
            message,
        )

    return (
        jsonify({"request": describe_request(item)}),
        201 if is_new else 200,
    )


@business_requests_api_bp.post("/<int:number>/code")
@api_login_required
@limiter.limit("10 per minute")
def confirm_request(number):
    code = read_text(read_body(), "code", 20)

    return jsonify(
        {
            "request": describe_request(
                enter_code(g.current_user.id, check_number(number), code)
            )
        }
    )


@business_requests_api_bp.post("/<int:number>/withdraw")
@api_login_required
@limiter.limit("30 per minute")
def withdraw_request(number):
    return jsonify(
        {
            "request": describe_request(
                withdraw(g.current_user.id, check_number(number))
            )
        }
    )


def read_body() -> dict[str, Any]:
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        raise OfferValidationError("Send an object.")

    return data


def check_number(number: int) -> int:
    if number > LARGEST_ID:
        raise RequestNotFoundError

    return number
