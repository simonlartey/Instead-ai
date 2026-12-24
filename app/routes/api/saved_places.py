from flask import Blueprint, current_app, g, jsonify, request

from app.authentication import api_login_required
from app.extensions import limiter
from app.schemas.saved_place import (
    MAX_DETAILS_PER_REQUEST,
    SavedPlaceValidationError,
    parse_saved_place_ids,
)
from app.services.saved_place_service import (
    SavedPlaceLimitError,
    SavedPlaceService,
)


# Place IDs are sent in the body to keep them out of server logs.
saved_places_api_bp = Blueprint(
    "saved_places_api",
    __name__,
    url_prefix="/api/v1/saved-places",
)


def _error(code: str, message: str, status: int):
    return jsonify(
        {
            "error": {
                "code": code,
                "message": message,
            }
        }
    ), status


@saved_places_api_bp.errorhandler(SavedPlaceValidationError)
def handle_invalid_request(error):
    return _error("invalid_saved_places", str(error), 400)


def _saved_places_response():
    place_ids = SavedPlaceService(g.current_user.id).list_place_ids()

    return jsonify({"place_ids": place_ids}), 200


@saved_places_api_bp.get("")
@api_login_required
def list_saved_places():
    """Return the IDs of the signed-in user's saved places."""

    return _saved_places_response()


@saved_places_api_bp.post("")
@api_login_required
@limiter.limit("60 per minute")
def save_places():
    """Save places to the signed-in user's account."""

    place_ids = parse_saved_place_ids(request.get_json(silent=True))

    try:
        SavedPlaceService(g.current_user.id).save(place_ids)
    except SavedPlaceLimitError as error:
        return _error("saved_places_full", str(error), 409)

    return _saved_places_response()


@saved_places_api_bp.post("/remove")
@api_login_required
@limiter.limit("60 per minute")
def remove_saved_places():
    """Remove places from the signed-in user's account."""

    SavedPlaceService(g.current_user.id).remove(
        parse_saved_place_ids(request.get_json(silent=True))
    )

    return _saved_places_response()


def _look_up_saved_places(get_details):
    place_ids = parse_saved_place_ids(
        request.get_json(silent=True),
        max_count=MAX_DETAILS_PER_REQUEST,
    )
    places, unavailable = SavedPlaceService(
        g.current_user.id
    ).load_details(
        place_ids,
        get_details,
    )

    return jsonify(
        {
            "places": places,
            "unavailable": unavailable,
        }
    ), 200


@saved_places_api_bp.post("/details")
@api_login_required
@limiter.limit(
    lambda: current_app.config.get(
        "SAVED_PLACES_RATE_LIMIT",
        "30 per hour",
    )
)
def load_saved_place_details():
    """Return names and addresses, which every card needs."""

    return _look_up_saved_places(
        current_app.extensions["places_provider"].get_place
    )


@saved_places_api_bp.post("/live-details")
@api_login_required
@limiter.limit(
    lambda: current_app.config.get(
        "SAVED_PLACES_LIVE_RATE_LIMIT",
        "90 per hour",
    )
)
def load_live_details():
    """Return ratings and hours, for the cards on screen."""

    return _look_up_saved_places(
        current_app.extensions["places_provider"].get_live_details
    )
