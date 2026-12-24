from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.extensions import limiter
from app.schemas.saved_list import (
    SavedListValidationError,
    parse_list_name,
)
from app.schemas.saved_place import (
    SavedPlaceValidationError,
    parse_saved_place_ids,
)
from app.services.saved_list_service import (
    SavedListConflictError,
    SavedListNotFoundError,
    SavedListService,
)


saved_lists_api_bp = Blueprint(
    "saved_lists_api",
    __name__,
    url_prefix="/api/v1/saved-lists",
)
# The routes for changes share one allowance.
change_limit = limiter.shared_limit("60 per minute", "saved_lists")


def _error(code: str, message: str, status: int):
    return jsonify(
        {
            "error": {
                "code": code,
                "message": message,
            }
        }
    ), status


@saved_lists_api_bp.errorhandler(SavedListValidationError)
@saved_lists_api_bp.errorhandler(SavedPlaceValidationError)
def handle_invalid_request(error):
    return _error("invalid_saved_list", str(error), 400)


@saved_lists_api_bp.errorhandler(SavedListNotFoundError)
def handle_missing_list(error):
    return _error("saved_list_not_found", str(error), 404)


@saved_lists_api_bp.errorhandler(SavedListConflictError)
def handle_conflict(error):
    return _error("saved_list_conflict", str(error), 409)


def _service() -> SavedListService:
    return SavedListService(g.current_user.id)


def _lists_response(status: int = 200, **values):
    return jsonify({"lists": _service().list_all(), **values}), status


@saved_lists_api_bp.get("")
@api_login_required
def show_lists():
    """Return the signed-in user's lists."""

    return _lists_response()


@saved_lists_api_bp.post("")
@api_login_required
@change_limit
def create_list():
    list_id = _service().create(
        parse_list_name(request.get_json(silent=True))
    )

    return _lists_response(201, created_id=list_id)


@saved_lists_api_bp.patch("/<int:list_id>")
@api_login_required
@change_limit
def rename_list(list_id: int):
    _service().rename(
        list_id,
        parse_list_name(request.get_json(silent=True)),
    )

    return _lists_response()


@saved_lists_api_bp.delete("/<int:list_id>")
@api_login_required
@change_limit
def delete_list(list_id: int):
    """Delete a list. Its places stay saved."""

    _service().delete(list_id)

    return _lists_response()


@saved_lists_api_bp.post("/<int:list_id>/places")
@api_login_required
@change_limit
def add_places(list_id: int):
    _service().add_places(
        list_id,
        parse_saved_place_ids(request.get_json(silent=True)),
    )

    return _lists_response()


@saved_lists_api_bp.post("/<int:list_id>/places/remove")
@api_login_required
@change_limit
def remove_places(list_id: int):
    """Take places out of a list. They stay saved."""

    _service().remove_places(
        list_id,
        parse_saved_place_ids(request.get_json(silent=True)),
    )

    return _lists_response()
