"""How an admin checks a request for a business, and decides."""

from typing import Any

from flask import Blueprint, g, jsonify

from app.authentication import admin_api_required
from app.businesses.models import CheckMethod
from app.businesses.request_review import (
    Waiting,
    approve,
    list_open,
    reject,
    start_check,
)
from app.offers.schemas import (
    OfferValidationError,
    read_text,
    read_version,
)
from app.routes.api.business_requests import (
    check_number,
    describe_request,
    handle_errors,
    read_body,
)


request_review_api_bp = Blueprint(
    "request_review_api",
    __name__,
    url_prefix="/api/v1/admin/business-requests",
)
handle_errors(request_review_api_bp)

LONGEST_REASON = 300


def describe_waiting(item: Waiting) -> dict:
    return {
        **describe_request(item.request),
        "version": item.request.version,
        "email": item.email,
        "area": item.community,
        "message": item.request.message,
        "method": item.request.method,
        "has_owner": item.has_owner,
    }


@request_review_api_bp.get("")
@admin_api_required
def show_open_requests():
    return jsonify(
        {"requests": [describe_waiting(item) for item in list_open()]}
    )


@request_review_api_bp.post("/<int:number>/code")
@admin_api_required
def create_code(number):
    """Return the code once. It goes to the business, not to the person."""

    data = read_body()

    try:
        method = CheckMethod(data.get("method", ""))
    except ValueError as error:
        raise OfferValidationError(
            "Choose how you reach the business."
        ) from error

    item, code = start_check(
        check_number(number), g.current_user.id, read_version(data), method
    )

    return jsonify({"code": code, "version": item.version})


@request_review_api_bp.post("/<int:number>/approve")
@admin_api_required
def approve_request(number):
    data = read_body()
    point = None

    if data.get("latitude") is not None or data.get("longitude") is not None:
        point = (
            _read_degrees(data, "latitude"),
            _read_degrees(data, "longitude"),
        )

    item = approve(
        check_number(number), g.current_user.id, read_version(data), point
    )

    return jsonify({"state": item.state, "business_id": item.business_id})


@request_review_api_bp.post("/<int:number>/reject")
@admin_api_required
def reject_request(number):
    data = read_body()
    item = reject(
        check_number(number),
        g.current_user.id,
        read_version(data),
        read_text(data, "reason", LONGEST_REASON),
    )

    return jsonify({"state": item.state})


def _read_degrees(data: dict[str, Any], name: str) -> float:
    value = data.get(name)

    # Its range, and the area, are checked where the business is added.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise OfferValidationError(f"{name} must be a number.")

    return float(value)
