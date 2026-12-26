"""The route for the demand of the area of a business."""

from flask import jsonify

from app.businesses.access import current_membership, requires
from app.businesses.permissions import Permission
from app.demand.models import Community
from app.extensions import db
from app.opportunities.demand import read_demand
from app.routes.api.businesses import businesses_api_bp, describe_business


@businesses_api_bp.get("/<int:business_id>/demand")
@requires(Permission.SEE_OPPORTUNITIES)
def show_demand(business_id):
    membership = current_membership()
    community = db.session.get_one(
        Community, membership.business.community_id
    )

    return jsonify(
        {
            "business": describe_business(membership),
            **read_demand(community),
        }
    )
