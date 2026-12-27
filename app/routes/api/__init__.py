from app.routes.api.account import account_api_bp
from app.routes.api.admin import admin_api_bp
# Adds its routes to the blueprint of the businesses.
from app.routes.api import (  # noqa: F401
    business_catalog,
    business_demand,
    business_offers,
    business_team,
    redemptions,
)
from app.routes.api.business_requests import business_requests_api_bp
from app.routes.api.businesses import (
    businesses_api_bp,
    my_businesses_api_bp,
)
from app.routes.api.deal_moderation import (
    deal_moderation_api_bp,
)
from app.routes.api.deals import deals_api_bp
from app.routes.api.demand import demand_api_bp
from app.routes.api.my_offers import my_offers_api_bp
from app.routes.api.offer_review import offer_review_api_bp
from app.routes.api.request_review import request_review_api_bp
from app.routes.api.saved_lists import saved_lists_api_bp
from app.routes.api.saved_places import saved_places_api_bp
from app.routes.api.search import search_api_bp
from app.routes.api.tip_moderation import (
    tip_moderation_api_bp,
)
from app.routes.api.tips import tips_api_bp
from app.routes.api.usage import usage_api_bp

__all__ = [
    "account_api_bp",
    "admin_api_bp",
    "business_requests_api_bp",
    "businesses_api_bp",
    "deal_moderation_api_bp",
    "deals_api_bp",
    "demand_api_bp",
    "my_businesses_api_bp",
    "my_offers_api_bp",
    "offer_review_api_bp",
    "request_review_api_bp",
    "saved_lists_api_bp",
    "saved_places_api_bp",
    "search_api_bp",
    "tip_moderation_api_bp",
    "tips_api_bp",
    "usage_api_bp",
]
