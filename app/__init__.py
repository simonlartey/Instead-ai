from functools import wraps

from flask import Flask, jsonify, request
from redis import Redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from werkzeug.middleware.proxy_fix import ProxyFix

from app.authentication import load_current_user
from app.demand.measurements import MeasurementSender
from app.extensions import db, limiter, migrate
from app.metrics import metrics_bp, set_up_metrics, watch_database
from app.observability import set_up_observability
from app.rate_limits import set_up_limits
from app.providers.assistant.conversation_decision_factory import (
    create_conversation_decision_provider,
)
from app.providers.assistant.factory import create_assistant_provider
from app.providers.places.factory import create_places_provider
from app.repositories.in_memory_search_session import (
    InMemorySearchSessionRepository,
)
from app.repositories.shared_search_session import (
    SharedSearchSessionRepository,
)
from app.services.conversation_manager import ConversationManager
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)
from app.security_headers import set_up_security_headers
from app.services.usage_service import UsageService
from app.startup import (
    allows_demo_sign_in,
    check_settings,
    require_checked_database,
)
from config import Config


UNCHECKED = {"health", "metrics"}


def _except_health_checks(function):
    """Health and metrics must work without a database or a user."""

    @wraps(function)
    def run():
        return None if request.blueprint in UNCHECKED else function()

    return run


def create_app(config_class=Config):
    """Create and configure the Instead Flask application."""

    app = Flask(__name__)

    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
    )

    app.config.from_object(config_class)
    check_settings(app.config)
    set_up_observability(app)
    set_up_metrics(app)
    set_up_security_headers(app)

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

    if app.config.get("REDIS_URL"):
        app.extensions["redis"] = Redis.from_url(
            app.config["REDIS_URL"],
            socket_connect_timeout=2,
            socket_timeout=2,
            # The library would try for seconds.
            retry=Retry(NoBackoff(), 0),
        )

    app.extensions[
        "search_session_repository"
    ] = (
        SharedSearchSessionRepository(app.extensions["redis"])
        if "redis" in app.extensions
        else InMemorySearchSessionRepository()
    )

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
    watch_database(app)
    migrate.init_app(app, db)

    app.extensions["usage_service"] = UsageService()

    if app.config.get("EVENTS_SERVICE_URL"):
        app.extensions["measurement_sender"] = MeasurementSender(
            app.config["EVENTS_SERVICE_URL"],
            app.config["EVENTS_SERVICE_SECRET"],
        )

    for check in (
        require_checked_database,
        # First, so that nobody is signed in with an account that a backup
        # brought back.
        app.extensions["usage_service"].clean_up_if_due,
        load_current_user,
    ):
        app.before_request(_except_health_checks(check))

    set_up_limits(app)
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
    from app.commands import (
        account_commands,
        business_commands,
        catalog_commands,
        community_commands,
        daily_command,
        demand_commands,
        demo_commands,
        events_commands,
        gaps_commands,
        message_commands,
        needs_commands,
        opportunities_commands,
        import_sqlite_command,
    )
    from app.oauth import create_google_blueprint
    from app.routes.api import (
        account_api_bp,
        admin_api_bp,
        business_requests_api_bp,
        businesses_api_bp,
        deal_moderation_api_bp,
        deals_api_bp,
        demand_api_bp,
        my_businesses_api_bp,
        my_offers_api_bp,
        offer_review_api_bp,
        request_review_api_bp,
        saved_lists_api_bp,
        saved_places_api_bp,
        search_api_bp,
        tip_moderation_api_bp,
        tips_api_bp,
        usage_api_bp,
    )
    from app.routes.auth import auth_bp
    from app.routes.demo import demo_bp
    from app.routes.health import health_bp
    from app.routes.main import main_bp
    from app.routes.portal import portal_bp

    app.cli.add_command(account_commands)
    app.cli.add_command(business_commands)
    app.cli.add_command(catalog_commands)
    app.cli.add_command(community_commands)
    app.cli.add_command(demo_commands)
    app.cli.add_command(events_commands)
    app.cli.add_command(demand_commands)
    app.cli.add_command(message_commands)
    app.cli.add_command(gaps_commands)
    app.cli.add_command(daily_command)
    app.cli.add_command(opportunities_commands)
    app.cli.add_command(needs_commands)
    app.cli.add_command(import_sqlite_command)

    app.register_blueprint(health_bp)
    app.register_blueprint(metrics_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(portal_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(search_api_bp)
    app.register_blueprint(usage_api_bp)
    app.register_blueprint(account_api_bp)
    app.register_blueprint(admin_api_bp)
    app.register_blueprint(tips_api_bp)
    app.register_blueprint(saved_lists_api_bp)
    app.register_blueprint(saved_places_api_bp)
    app.register_blueprint(tip_moderation_api_bp)
    app.register_blueprint(deals_api_bp)
    app.register_blueprint(demand_api_bp)
    app.register_blueprint(businesses_api_bp)
    app.register_blueprint(my_businesses_api_bp)
    app.register_blueprint(my_offers_api_bp)
    app.register_blueprint(offer_review_api_bp)
    app.register_blueprint(business_requests_api_bp)
    app.register_blueprint(request_review_api_bp)
    app.register_blueprint(
        deal_moderation_api_bp
    )

    if allows_demo_sign_in(app.config):
        app.register_blueprint(demo_bp)

    if app.config.get("ENVIRONMENT") != "demo":
        app.register_blueprint(
            create_google_blueprint(),
            url_prefix="/login",
        )

    return app
