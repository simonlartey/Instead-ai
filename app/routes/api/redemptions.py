"""The route where the people of a business take a code."""

from flask import g, jsonify, request

from app.businesses.access import current_membership, requires
from app.businesses.permissions import Permission
from app.extensions import limiter
from app.offers.claims import ClaimRefusedError
from app.offers.redemption import UnknownCodeError, redeem
from app.offers.schemas import read_id, read_text
from app.routes.api.businesses import businesses_api_bp, error_response


@businesses_api_bp.errorhandler(UnknownCodeError)
def handle_unknown_code(error):
    """Also for the code of another business."""

    return error_response(
        "unknown_code", "No place here has this code. Check each letter.", 404
    )


@businesses_api_bp.errorhandler(ClaimRefusedError)
def handle_refused_code(error):
    return error_response("conflict", str(error), 409)


@businesses_api_bp.post("/<int:business_id>/redemptions")
@requires(Permission.REDEEM_OFFERS)
@limiter.limit("30 per minute")
def redeem_code(business_id):
    """Use a place. Repeating a request with the same ID is safe."""

    data = request.get_json(silent=True)
    offer = redeem(
        current_membership().business,
        g.current_user.id,
        read_text(data, "code", 20),
        read_id(data, "request_id"),
    )

    # Nothing about the person. They are at the counter.
    return jsonify(
        {
            "offer": {
                "title": offer.title,
                "details": offer.details,
                "price_cents": offer.price_cents,
            }
        }
    )
