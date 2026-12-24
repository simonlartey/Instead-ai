from flask import Blueprint, g, jsonify, request

from app.authentication import api_login_required
from app.demand.report import (
    ReportError,
    build_demand_report,
    build_jobs_report,
    parse_report_choice,
)
from app.services.usage_service import can_view_usage


admin_api_bp = Blueprint("admin_api", __name__, url_prefix="/api/v1/admin")


def _error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status


@admin_api_bp.before_request
@api_login_required
def require_viewer():
    # The same people as the usage page, and the same answer to others.
    if not can_view_usage(g.current_user):
        return _error("not_found", "Not found.", 404)

    return None


@admin_api_bp.get("/demand")
def show_demand():
    """Return the totals of one area on one day, without small groups."""

    try:
        return jsonify(
            build_demand_report(**parse_report_choice(request.args))
        )
    except ReportError as error:
        return _error("invalid_report", str(error), 400)


@admin_api_bp.get("/jobs")
def show_jobs():
    """Return how many events wait, were handled and have failed."""

    return jsonify(build_jobs_report())
