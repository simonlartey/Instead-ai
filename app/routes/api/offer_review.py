"""Lets an admin read the offers of real businesses before people do."""

from flask import Blueprint, g, jsonify, request

from app.authentication import admin_api_required
from app.businesses.members import BusinessNotFoundError
from app.offers.schemas import (
    LONGEST_NOTE,
    OfferValidationError,
    read_text,
    read_version,
)
from app.offers.service import (
    OfferConflictError,
    OfferNotFoundError,
    find_business_of,
    list_for_review,
    take_step,
)
from app.offers.steps import Action
from app.routes.api.business_offers import describe_offer
from app.routes.api.businesses import error_response


offer_review_api_bp = Blueprint(
    "offer_review_api", __name__, url_prefix="/api/v1/admin/offers"
)


@offer_review_api_bp.errorhandler(OfferValidationError)
def handle_invalid(error):
    return error_response("invalid_offer", str(error), 400)


@offer_review_api_bp.errorhandler(OfferConflictError)
def handle_conflict(error):
    return error_response("conflict", str(error), 409)


@offer_review_api_bp.errorhandler(OfferNotFoundError)
@offer_review_api_bp.errorhandler(BusinessNotFoundError)
def handle_missing(error):
    return error_response("not_found", "This does not exist.", 404)


@offer_review_api_bp.get("")
@admin_api_required
def show_waiting_offers():
    return jsonify(
        {
            "offers": [
                {**describe_offer(offer), "business": business.name}
                for offer, business in list_for_review()
            ]
        }
    )


@offer_review_api_bp.post("/<int:offer_id>/approve")
@admin_api_required
def approve_offer(offer_id):
    return _review(offer_id, Action.APPROVE)


@offer_review_api_bp.post("/<int:offer_id>/send-back")
@admin_api_required
def send_back_offer(offer_id):
    """The note says what the business should change."""

    note = read_text(request.get_json(silent=True), "note", LONGEST_NOTE)

    return _review(offer_id, Action.SEND_BACK, note)


def _review(offer_id: int, action: Action, note: str | None = None):
    offer = take_step(
        find_business_of(offer_id),
        g.current_user.id,
        offer_id,
        read_version(request.get_json(silent=True)),
        action,
        note,
    )

    return jsonify({"offer": describe_offer(offer)})
