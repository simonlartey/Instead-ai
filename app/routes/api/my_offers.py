"""What a person can do with the offers for something they asked for."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.demand.schemas import DemandValidationError, parse_flag
from app.extensions import limiter
from app.offers.agreement import set_messages, wants_messages
from app.offers.claims import (
    ClaimRefusedError,
    cancel_claim,
    claim_place,
    count_taken,
    list_held,
)
from app.offers.interest import (
    PersonalOffer,
    list_for,
    say_yes,
    take_back_yes,
)
from app.offers.models import ClaimState, OfferClaim, OfferState
from app.offers.messages import list_messages, mark_read
from app.offers.redemption import open_code
from app.offers.schemas import (
    LARGEST_ID,
    OfferValidationError,
    read_id,
    read_number,
)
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
@my_offers_api_bp.errorhandler(OfferValidationError)
def handle_invalid(error):
    return error_response("invalid_request", str(error), 400)


@my_offers_api_bp.errorhandler(OfferNotFoundError)
def handle_missing(error):
    """Also for an offer that exists, but not for this person."""

    return error_response("not_found", "This does not exist.", 404)


@my_offers_api_bp.errorhandler(ClaimRefusedError)
def handle_refused(error):
    return error_response("conflict", str(error), 409)


def _describe_claim(claim: OfferClaim) -> dict:
    return {
        "id": claim.id,
        "state": claim.state_at(datetime.now(timezone.utc)),
        "expires_at": claim.expires_at.isoformat(),
    }


def _describe(
    item: PersonalOffer, claim: OfferClaim | None, taken: int
) -> dict:
    offer, location = item.offer, item.location
    # It ends at midnight in its town, so the last day is the one before.
    last_day = offer.ends_at and (
        (offer.ends_at - timedelta(microseconds=1))
        .astimezone(ZoneInfo(item.time_zone))
        .date()
        .isoformat()
    )

    return {
        "id": offer.id,
        "business": item.business.name,
        "is_synthetic": offer.is_synthetic,
        "title": offer.title,
        "details": offer.details,
        "price_cents": offer.price_cents,
        "need": describe_need(offer),
        # The business may still be asking, or not have decided yet.
        "is_published": offer.state == OfferState.PUBLISHED,
        "last_day": last_day,
        "time_zone": item.time_zone,
        "latitude": location.latitude,
        "longitude": location.longitude,
        "said_yes": item.said_yes,
        # Not how many are left, as that says when somebody else came.
        "is_full": taken >= offer.capacity,
        "claim": claim and _describe_claim(claim),
    }


@my_offers_api_bp.get("/offers")
@api_login_required
def show_offers():
    """Return the offers for what this person asked for."""

    claims = list_held(g.current_user.id)
    held = [
        offer_id
        for offer_id, claim in claims.items()
        if claim.state == ClaimState.HELD
    ]
    items = list_for(g.current_user.id, held=held)
    taken = count_taken([item.offer.id for item in items])

    return jsonify(
        {
            "offers": [
                _describe(
                    item, claims.get(item.offer.id), taken[item.offer.id]
                )
                for item in items
            ]
        }
    )


@my_offers_api_bp.post("/offers/<int:offer_id>/claims")
@api_login_required
@change_limit
def add_claim(offer_id):
    """Keep a place. Repeating a request with the same ID is safe."""

    claim, is_new = claim_place(
        g.current_user.id,
        offer_id,
        read_id(request.get_json(silent=True), "request_id"),
    )

    return jsonify({"claim": _describe_claim(claim)}), 201 if is_new else 200


@my_offers_api_bp.post("/claims/<int:claim_id>/cancel")
@api_login_required
@change_limit
def give_place_back(claim_id):
    claim = cancel_claim(g.current_user.id, claim_id)

    return jsonify({"claim": _describe_claim(claim)})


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


@my_offers_api_bp.post("/claims/<int:claim_id>/code")
@api_login_required
@change_limit
def show_code(claim_id):
    """Return a new code. The one from before stops working."""

    return jsonify({"code": open_code(g.current_user.id, claim_id)})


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


@my_offers_api_bp.get("/messages")
@api_login_required
def show_messages():
    return jsonify(
        {
            "messages": [
                {
                    "id": message.id,
                    "kind": message.kind,
                    "offer_id": offer.id,
                    "title": offer.title,
                    "business": business.name,
                    "business_id": business.id,
                    "is_read": message.read_at is not None,
                    "created_at": message.created_at.isoformat(),
                }
                for message, offer, business in list_messages(
                    g.current_user.id
                )
            ]
        }
    )


@my_offers_api_bp.post("/messages/read")
@api_login_required
@change_limit
def read_messages():
    data = request.get_json(silent=True)
    up_to = read_number(data, "up_to", 1, LARGEST_ID)
    mark_read(g.current_user.id, up_to)

    return jsonify({"read_up_to": up_to})
