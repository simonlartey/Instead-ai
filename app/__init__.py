from flask import Flask, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

from app.authentication import load_current_user
from app.extensions import db, limiter, migrate
from app.providers.assistant.conversation_decision_factory import (
    create_conversation_decision_provider,
)
from app.providers.assistant.factory import create_assistant_provider
from app.providers.places.factory import create_places_provider
from app.repositories.in_memory_search_session import (
    InMemorySearchSessionRepository,
)
from app.services.conversation_manager import ConversationManager
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)
from app.services.usage_service import UsageService
from config import DEVELOPMENT_SECRET_KEY, Config


def _require_secret_key(config) -> None:
    """Stop a production start with a key that others could know."""

    if not config.get("IS_PRODUCTION"):
        return

    key = (config.get("SECRET_KEY") or "").strip()

    # The example files use values that start with "replace-with-".
    if (
        not key
        or key == DEVELOPMENT_SECRET_KEY
        or key.startswith("replace-with-")
    ):
        raise RuntimeError(
            "Set SECRET_KEY to a long random value in production."
        )


def create_app(config_class=Config):
    """Create and configure the CityGuide Flask application."""

    app = Flask(__name__)

    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
    )

    app.config.from_object(config_class)
    _require_secret_key(app.config)

    @app.before_request
    def reject_invalid_google_oauth_callbacks():
        """Reject direct visits to the Google OAuth callback endpoint."""
        if request.path != "/login/google/authorized":
            return None

        if request.args.get("code") or request.args.get("error"):
            return None

        return (
            "Invalid OAuth callback request.",
            400,
            {
                "X-Robots-Tag": "noindex, nofollow",
                "Content-Type": "text/plain; charset=utf-8",
            },
        )

    app.extensions[
        "search_session_repository"
    ] = InMemorySearchSessionRepository()

    app.extensions[
        "conversation_manager"
    ] = ConversationManager(
        app.extensions["search_session_repository"]
    )

    app.extensions["assistant_provider"] = create_assistant_provider(
        app.config
    )

    app.extensions[
        "conversation_decision_provider"
    ] = create_conversation_decision_provider(
        app.config
    )

    app.extensions[
        "conversation_orchestrator"
    ] = ConversationOrchestrator(
        decision_provider=app.extensions[
            "conversation_decision_provider"
        ]
    )

    app.extensions["places_provider"] = create_places_provider(
        app.config
    )

    db.init_app(app)
    migrate.init_app(app, db)

    app.extensions["usage_service"] = UsageService()

    app.before_request(load_current_user)
    app.before_request(
        app.extensions["usage_service"].clean_up_if_due
    )
    limiter.init_app(app)

    @app.errorhandler(429)
    def handle_rate_limit(error):
        """Return rate-limit errors in the standard API format."""

        response = jsonify(
            {
                "error": {
                    "code": "rate_limit_exceeded",
                    "message": (
                        "You have made too many requests. "
                        "Please try again later."
                    ),
                }
            }
        )
        response.status_code = 429

        return response

    from app import models  # noqa: F401
    from app.oauth import create_google_blueprint
    from app.routes.api import (
        deal_moderation_api_bp,
        deals_api_bp,
        saved_places_api_bp,
        search_api_bp,
        tip_moderation_api_bp,
        tips_api_bp,
        usage_api_bp,
    )
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(search_api_bp)
    app.register_blueprint(usage_api_bp)
    app.register_blueprint(tips_api_bp)
    app.register_blueprint(saved_places_api_bp)
    app.register_blueprint(tip_moderation_api_bp)
    app.register_blueprint(deals_api_bp)
    app.register_blueprint(
        deal_moderation_api_bp
    )

    google_blueprint = create_google_blueprint()

    app.register_blueprint(
        google_blueprint,
        url_prefix="/login",
    )

    return app
