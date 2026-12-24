from datetime import timezone

from flask import Blueprint, current_app, jsonify

from app.authentication import admin_api_required
from app.models.place_tip import PlaceTip
from app.schemas.saved_place import PLACE_ID_PATTERN
from app.services.place_lookup import look_up_places
from app.services.place_tip_service import (
    InvalidTipStatusTransitionError,
    PlaceTipService,
    TipNotFoundError,
)


# Each name is one paid lookup when the review screen is opened.
MAX_PLACE_NAMES = 20


tip_moderation_api_bp = Blueprint(
    "tip_moderation_api",
    __name__,
    url_prefix="/api/v1/admin/tips",
)


def _look_up_place_names(tips: list[PlaceTip]) -> dict[str, str]:
    """Return current names for the first places awaiting review."""

    place_ids = [
        place_id
        for place_id in dict.fromkeys(tip.place_id for tip in tips)
        if PLACE_ID_PATTERN.fullmatch(place_id)
    ]
    places = look_up_places(
        current_app.extensions["places_provider"].get_place,
        place_ids[:MAX_PLACE_NAMES],
    )

    return {
        place_id: place["name"]
        for place_id, place in places.items()
        if place is not None
    }


def _serialize_pending_tip(
    tip: PlaceTip,
    place_name: str | None,
) -> dict:
    """Serialize a tip for review, without saying who wrote it."""

    created_at = tip.created_at

    # SQLite returns times without a zone. They are saved in UTC.
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)

    return {
        "id": tip.id,
        "place_id": tip.place_id,
        "place_name": place_name,
        "text": tip.text,
        "created_at": created_at.isoformat(),
    }


def _moderation_response(change_status, tip_id: int):
    """Run a moderation step and return its result."""

    try:
        tip = change_status(tip_id)
    except TipNotFoundError as error:
        code, message, status = "tip_not_found", str(error), 404
    except InvalidTipStatusTransitionError as error:
        code, message, status = (
            "invalid_status_transition",
            str(error),
            409,
        )
    else:
        return jsonify(
            {
                "tip": {
                    "id": tip.id,
                    "status": tip.status.value,
                },
                "message": f"The tip was {tip.status.value}.",
            }
        ), 200

    return jsonify(
        {
            "error": {
                "code": code,
                "message": message,
            }
        }
    ), status


@tip_moderation_api_bp.get("/pending")
@admin_api_required
def list_pending_tips():
    """Return tips awaiting review."""

    pending = PlaceTipService().list_pending_tips()
    names = _look_up_place_names(pending)
    tips = [
        _serialize_pending_tip(tip, names.get(tip.place_id))
        for tip in pending
    ]

    return jsonify(
        {
            "tip_count": len(tips),
            "tips": tips,
        }
    ), 200


@tip_moderation_api_bp.post("/<int:tip_id>/approve")
@admin_api_required
def approve_tip(tip_id: int):
    """Approve a pending tip."""

    return _moderation_response(
        PlaceTipService().approve_tip,
        tip_id,
    )


@tip_moderation_api_bp.post("/<int:tip_id>/reject")
@admin_api_required
def reject_tip(tip_id: int):
    """Reject a pending tip."""

    return _moderation_response(
        PlaceTipService().reject_tip,
        tip_id,
    )


@tip_moderation_api_bp.post("/<int:tip_id>/remove")
@admin_api_required
def remove_tip(tip_id: int):
    """Stop showing an approved tip."""

    return _moderation_response(
        PlaceTipService().remove_tip,
        tip_id,
    )
