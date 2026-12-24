from flask import Blueprint, current_app, g, jsonify, request

from app.authentication import api_login_required
from app.demand.choices import describe_search
from app.demand.consent import CONSENT_VERSION, find_consent, set_consent
from app.demand.models import ConsentRecord, ConsumerRequest
from app.demand.requests import (
    CommunityNotFoundError,
    RequestNotFoundError,
    TooManyRequestsError,
    cancel_request,
    list_communities,
    list_requests,
    save_feedback,
    save_request,
)
from app.demand.schemas import (
    DemandValidationError,
    parse_community_id,
    parse_flag,
    parse_session_id,
    parse_wish,
)
from app.extensions import limiter


demand_api_bp = Blueprint("demand_api", __name__, url_prefix="/api/v1")

# The routes for changes share one allowance.
change_limit = limiter.shared_limit("30 per minute", "demand")


def _error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


@demand_api_bp.errorhandler(DemandValidationError)
def handle_invalid_request(error):
    return _error("invalid_demand_request", str(error), 400)


@demand_api_bp.errorhandler(CommunityNotFoundError)
def handle_missing_community(error):
    return _error("community_not_found", str(error), 404)


@demand_api_bp.errorhandler(RequestNotFoundError)
def handle_missing_request(error):
    return _error("request_not_found", str(error), 404)


@demand_api_bp.errorhandler(TooManyRequestsError)
def handle_too_many_requests(error):
    return _error("too_many_open_requests", str(error), 409)


def _json():
    return request.get_json(silent=True)


def _serialize_consent(consent: ConsentRecord | None) -> dict:
    return {
        "demand_sharing": {
            "granted": consent is not None,
            "version": CONSENT_VERSION,
            "granted_at": (
                consent.granted_at.isoformat() if consent else None
            ),
        }
    }


def _serialize_request(item: ConsumerRequest) -> dict:
    return {
        "id": str(item.id),
        "community": item.community.name,
        "category": item.category,
        "budget_cents": item.budget_cents,
        "time_window": item.time_window,
        "needs": item.needs,
        "status": item.status,
        "is_shared": item.is_shared,
        "created_at": item.created_at.isoformat(),
    }


@demand_api_bp.get("/me/consents")
@api_login_required
def show_consents():
    return jsonify(_serialize_consent(find_consent(g.current_user.id)))


@demand_api_bp.put("/me/consents")
@api_login_required
@change_limit
def update_consents():
    """Agree to share demand, or stop and delete what was shared."""

    granted = parse_flag(_json(), "demand_sharing")

    return jsonify(
        _serialize_consent(set_consent(g.current_user.id, granted))
    )


@demand_api_bp.get("/communities")
@api_login_required
def show_communities():
    """Return the areas where this person can ask for something."""

    return jsonify(
        {
            "communities": [
                {
                    "id": item.id,
                    "name": item.name,
                    "latitude": item.latitude,
                    "longitude": item.longitude,
                    "radius_km": item.radius_km,
                    "minimum_group_size": item.minimum_group_size,
                    "is_synthetic": item.is_synthetic,
                }
                for item in list_communities(g.current_user)
            ]
        }
    )


@demand_api_bp.post("/needs")
@api_login_required
@change_limit
def create_need():
    """Save what someone needs. Repeating a request is safe."""

    data = _json()
    item, is_new = save_request(
        g.current_user,
        parse_community_id(data),
        parse_wish(data),
    )

    return jsonify(
        {"request": _serialize_request(item)}
    ), 201 if is_new else 200


@demand_api_bp.get("/me/needs")
@api_login_required
def show_needs():
    return jsonify(
        {
            "requests": [
                _serialize_request(item)
                for item in list_requests(g.current_user.id)
            ]
        }
    )


@demand_api_bp.post("/me/needs/<uuid:request_id>/cancel")
@api_login_required
@change_limit
def cancel_need(request_id):
    item = cancel_request(g.current_user.id, request_id)

    return jsonify({"request": _serialize_request(item)})


@demand_api_bp.post("/search-feedback")
@api_login_required
@change_limit
def create_search_feedback():
    """Count whether a search helped, and suggest a request."""

    data = _json()
    session_id = parse_session_id(data)
    was_found = parse_flag(data, "found")
    session = current_app.extensions["conversation_manager"].get_session(
        session_id,
        g.current_user.id,
    )

    if session is None:
        return _error(
            "search_session_not_found",
            "The search does not exist.",
            404,
        )

    wish = describe_search(session.intent)
    is_saved = save_feedback(
        g.current_user,
        parse_community_id(data),
        session_id,
        was_found=was_found,
        wish=wish,
    )

    return jsonify({"saved": is_saved, "suggestion": wish})
