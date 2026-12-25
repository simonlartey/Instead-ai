"""What a person can do with the offers for something they asked for."""

from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.demand.schemas import DemandValidationError, parse_flag
from app.extensions import limiter
from app.offers.agreement import set_messages, wants_messages
from app.offers.interest import list_asked, say_yes, take_back_yes
from app.offers.service import OfferNotFoundError
from app.opportunities.reading import describe_need
from app.routes.api.businesses import error_response


my_offers_api_bp = Blueprint(
    "my_offers_api", __name__, url_prefix="/api/v1/me"
)

change_limit = limiter.shared_limit("30 per minute", "my_offers")


@my_offers_api_bp.after_request
def keep_private(response):
    response.headers["Cache-Control"] = "private, no-store"

    return response


@my_offers_api_bp.errorhandler(DemandValidationError)
def handle_invalid(error):
    return error_response("invalid_request", str(error), 400)


@my_offers_api_bp.errorhandler(OfferNotFoundError)
def handle_missing(error):
    """Also for an offer that exists, but not for this person."""

    return error_response("not_found", "This does not exist.", 404)


@my_offers_api_bp.get("/offers")
@api_login_required
def show_offers():
    """Return offers that are not published yet. A yes binds nobody."""

    return jsonify(
        {
            "offers": [
                {
                    "id": offer.id,
                    "business": business.name,
                    "is_synthetic": offer.is_synthetic,
                    "title": offer.title,
                    "details": offer.details,
                    "price_cents": offer.price_cents,
                    "need": describe_need(offer),
                    "said_yes": said_yes,
                }
                for offer, business, said_yes in list_asked(g.current_user.id)
            ]
        }
    )


@my_offers_api_bp.put("/offers/<int:offer_id>/interest")
@api_login_required
@change_limit
def add_interest(offer_id):
    say_yes(g.current_user.id, offer_id)

    return jsonify({"said_yes": True})


@my_offers_api_bp.delete("/offers/<int:offer_id>/interest")
@api_login_required
@change_limit
def remove_interest(offer_id):
    """The same answer for each offer, so it tells nothing about it."""

    take_back_yes(g.current_user.id, offer_id)

    return jsonify({"said_yes": False})


@my_offers_api_bp.get("/messages/agreement")
@api_login_required
def show_agreement():
    return jsonify({"allowed": wants_messages(g.current_user.id)})


@my_offers_api_bp.put("/messages/agreement")
@api_login_required
@change_limit
def change_agreement():
    allowed = parse_flag(request.get_json(silent=True), "allowed")
    set_messages(g.current_user.id, allowed)

    return jsonify({"allowed": allowed})
