from flask import (
    Blueprint,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from app.services.demo_service import list_demo_people


auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/login")
def login():
    return render_template(
        "login.html",
        oauth_error=request.args.get("oauth_error"),
        has_google="google" in current_app.blueprints,
        demo_people=(
            list_demo_people()
            if "demo" in current_app.blueprints
            else []
        ),
    )


@auth_bp.get("/signup")
def signup():
    return redirect(url_for("auth.login"))


@auth_bp.post("/logout")
def logout():
    session.clear()

    return redirect(url_for("auth.login"))
