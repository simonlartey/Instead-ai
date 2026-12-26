from flask import Blueprint, abort, redirect, request, session

from app.extensions import limiter
from app.routes.portal import find_start
from app.services.demo_service import list_demo_people


# Registered only where demo sign-in is allowed. See create_app.
demo_bp = Blueprint("demo", __name__, url_prefix="/demo")


@demo_bp.post("/sign-in")
@limiter.limit("10 per minute")
def sign_in():
    """Sign in as an invented person. Real accounts are never found."""

    person_id = request.form.get("person", "")
    person = next(
        (
            person
            for person in list_demo_people()
            if str(person.id) == person_id
        ),
        None,
    )

    if person is None:
        abort(404)

    session.clear()
    session["user_id"] = person.id

    return redirect(find_start(person.id))
