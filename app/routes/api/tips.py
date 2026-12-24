from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.extensions import limiter
from app.schemas.place_tip import (
    PlaceTipSubmission,
    TipValidationError,
    parse_place_ids,
)
from app.services.place_tip_service import (
    DuplicateTipError,
    PlaceTipService,
    can_submit_tips,
)


tips_api_bp = Blueprint(
    "tips_api",
    __name__,
    url_prefix="/api/v1/tips",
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


@tips_api_bp.post("")
@api_login_required
@limiter.limit("10 per day")
def submit_tip():
    """Accept a tip about a place from an eligible student."""

    if not can_submit_tips(g.current_user):
        return _error(
            "tip_not_allowed",
            "Sign in with your student Google account to write tips.",
            403,
        )

    try:
        submission = PlaceTipSubmission.from_dict(
            request.get_json(silent=True)
        )
        tip = PlaceTipService().submit_tip(
            submission,
            author=g.current_user,
        )
    except TipValidationError as error:
        return _error("invalid_tip", str(error), 400)
    except DuplicateTipError as error:
        return _error("tip_already_exists", str(error), 409)

    return jsonify(
        {
            "tip": {
                "id": tip.id,
                "status": tip.status.value,
            },
            "message": "Your tip is waiting for review.",
        }
    ), 201


# A POST keeps the places someone is looking at out of URLs, and so out
# of server logs.
@tips_api_bp.post("/lookup")
@api_login_required
@limiter.limit("120 per minute")
def look_up_tips():
    """Return approved tips for up to 20 places."""

    try:
        place_ids = parse_place_ids(request.get_json(silent=True))
    except TipValidationError as error:
        return _error("invalid_tip_lookup", str(error), 400)

    tips_by_place = PlaceTipService().list_approved_tips(place_ids)

    return jsonify(
        {
            "tips": {
                place_id: [
                    {"id": tip.id, "text": tip.text}
                    for tip in tips
                ]
                for place_id, tips in tips_by_place.items()
            }
        }
    ), 200
