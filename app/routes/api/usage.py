from flask import Blueprint, current_app, g, jsonify, request

from app.authentication import api_login_required
from app.extensions import db, limiter
from app.models.usage import UsageAction
from app.services.usage_service import PLACE_ACTIONS


usage_api_bp = Blueprint(
    "usage_api",
    __name__,
    url_prefix="/api/v1",
)


def _json_object() -> dict:
    data = request.get_json(silent=True)

    return data if isinstance(data, dict) else {}


def _invalid(message: str):
    return jsonify(
        {
            "error": {
                "code": "invalid_usage_request",
                "message": message,
            }
        }
    ), 400


@usage_api_bp.post("/usage/place-actions")
@api_login_required
@limiter.limit("120 per minute")
def record_place_action():
    """Count an action the signed-in user took on a place."""

    data = _json_object()
    place_id = data.get("place_id")

    try:
        action = UsageAction(data.get("action"))
    except ValueError:
        action = None

    if (
        action not in PLACE_ACTIONS
        or not isinstance(place_id, str)
        or not 0 < len(place_id) <= 255
    ):
        return _invalid("The place action is not valid.")

    current_app.extensions["usage_service"].record_place_action(
        action,
        place_id,
    )

    return "", 204


@usage_api_bp.put("/usage/search-text-sharing")
@api_login_required
def update_search_text_sharing():
    """Turn saving of the user's future search text on or off."""

    enabled = _json_object().get("enabled")

    if not isinstance(enabled, bool):
        return _invalid("Enabled must be true or false.")

    g.current_user.shares_search_text = enabled
    db.session.commit()

    return jsonify({"enabled": enabled}), 200
