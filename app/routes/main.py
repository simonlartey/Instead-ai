from flask import (
    Blueprint,
    abort,
    current_app,
    g,
    make_response,
    render_template,
    request,
)

from app.authentication import is_admin, login_required
from app.businesses.members import can_open_portal
from app.businesses.models import CheckMethod
from app.businesses.request_review import list_open
from app.businesses.requests import list_areas
from app.demand.choices import CATEGORY_LABELS, FORM_CHOICES
from app.demand.consent import find_consent
from app.demand.report import (
    TIME_LABELS,
    ReportError,
    build_demand_report,
    build_jobs_report,
    parse_report_choice,
)
from app.offers.agreement import wants_messages
from app.offers.schemas import LONGEST_NOTE
from app.offers.service import list_for_review
from app.opportunities.reading import describe_need
from app.security_headers import allow_google_maps, allow_photos
from app.services.discovery_service import DISCOVERY_SECTIONS
from app.services.place_tip_service import can_submit_tips
from app.services.usage_service import can_view_usage

main_bp = Blueprint("main", __name__)

METHOD_LABELS = {
    CheckMethod.PHONE: "I call them",
    CheckMethod.VISIT: "I go there",
    CheckMethod.LETTER: "I write a letter",
}


@main_bp.get("/")
def index():
    return render_template("index.html")


@main_bp.get("/terms")
def terms():
    return render_template("terms.html")


@main_bp.get("/privacy")
def privacy():
    return render_template("privacy.html")


@main_bp.get("/dashboard")
@login_required
def dashboard():
    maps_key = current_app.config.get("MAPS_JAVASCRIPT_API_KEY")
    script_word = allow_google_maps() if maps_key else None

    if not maps_key:
        allow_photos()

    return render_template(
        "dashboard.html",
        current_user=g.current_user,
        can_view_usage=can_view_usage(g.current_user),
        can_open_portal=can_open_portal(g.current_user.id),
        can_submit_tips=can_submit_tips(g.current_user),
        demand_choices=FORM_CHOICES,
        wants_messages=wants_messages(g.current_user.id),
        shares_demand=find_consent(g.current_user.id) is not None,
        discovery_sections=DISCOVERY_SECTIONS,
        maps_javascript_api_key=maps_key,
        script_word=script_word,
        google_map_id=current_app.config.get(
            "GOOGLE_MAP_ID"
        ),
    )


@main_bp.get("/admin/usage")
@login_required
def usage():
    # Answer 404 so other users cannot tell that the page exists.
    if not can_view_usage(g.current_user):
        abort(404)

    return render_template(
        "usage.html",
        report=current_app.extensions[
            "usage_service"
        ].build_report(),
    )


@main_bp.get("/register-business")
@login_required
def register_business():
    """The page holds no requests. They come from the API."""

    return render_template(
        "register_business.html", areas=list_areas(g.current_user)
    )


@main_bp.get("/admin/businesses")
@login_required
def business_requests():
    if not is_admin(g.current_user):
        abort(404)

    page = make_response(
        render_template(
            "business_requests.html",
            waiting=list_open(),
            methods=METHOD_LABELS,
        )
    )
    # It shows the emails of people who asked.
    page.headers["Cache-Control"] = "private, no-store"

    return page


@main_bp.get("/admin/offers")
@login_required
def offers():
    if not is_admin(g.current_user):
        abort(404)

    return render_template(
        "offers.html",
        waiting=[
            (offer, business, describe_need(offer))
            for offer, business in list_for_review()
        ],
        longest_note=LONGEST_NOTE,
    )


@main_bp.get("/admin/demand")
@login_required
def demand():
    if not can_view_usage(g.current_user):
        abort(404)

    try:
        report = build_demand_report(**parse_report_choice(request.args))
    except ReportError:
        abort(404)

    return render_template(
        "demand.html",
        report=report,
        jobs=build_jobs_report(),
        category_labels=CATEGORY_LABELS,
        time_labels=TIME_LABELS,
    )
