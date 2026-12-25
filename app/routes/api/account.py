from flask import Blueprint, g, session

from app.authentication import api_login_required
from app.extensions import limiter
from app.routes.api.businesses import error_response
from app.services.account_service import (
    AccountDeletionError,
    delete_account,
)


account_api_bp = Blueprint(
    "account_api", __name__, url_prefix="/api/v1/account"
)


@account_api_bp.delete("")
@api_login_required
@limiter.limit("5 per minute")
def delete_my_account():
    """Delete the signed-in account for good, and sign out."""

    try:
        delete_account(g.current_user.id)
    except AccountDeletionError as error:
        return error_response("account_not_deleted", str(error), 409)

    session.clear()

    return "", 204
