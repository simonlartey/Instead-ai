from pathlib import Path

from flask import Blueprint, abort, current_app, g, send_from_directory

from app.authentication import login_required
from app.businesses.members import can_open_portal


portal_bp = Blueprint("portal", __name__)


@portal_bp.get("/business", strict_slashes=False)
@portal_bp.get("/business/<path:page>")
@login_required
def show_portal(page=None):
    """
    Return the page that the portal runs in. It holds no data.

    What the portal shows comes from /api/v1/businesses, which checks
    each request again.
    """

    # Answer 404 so other users cannot tell that the page exists.
    if not can_open_portal(g.current_user.id):
        abort(404)

    folder = Path(current_app.static_folder) / "portal"

    if not (folder / "index.html").is_file():
        return (
            "The portal is not built yet. See portal/README.md.",
            503,
            {"Content-Type": "text/plain; charset=utf-8"},
        )

    response = send_from_directory(folder, "index.html")
    # The page names the newest files, so ask for it each time.
    response.headers["Cache-Control"] = "private, no-cache"

    return response
