"""The routes for the own catalog of a business."""

from flask import current_app, g, jsonify, request

from app.businesses.access import current_membership, requires
from app.businesses.catalog import (
    CatalogConflictError,
    CatalogItemNotFoundError,
    LocationCatalog,
    add_offer,
    change_hours,
    change_offer,
    delete_offer,
    describe_hours,
    find_today,
    read_catalog,
)
from app.businesses.catalog_schemas import (
    CatalogValidationError,
    parse_hours,
    parse_id,
    parse_offer,
    parse_request_id,
)
from app.businesses.permissions import Permission
from app.catalog.facts import freshness_problem
from app.catalog.models import CatalogOffering
from app.demand.choices import CATEGORY_LABELS, NEED_LABELS
from app.extensions import limiter
from app.routes.api.businesses import (
    businesses_api_bp,
    describe_business,
    error_response,
    handle_not_found,
    list_choices,
)


# The routes for changes share one allowance.
change_limit = limiter.shared_limit("60 per minute", "business_changes")

businesses_api_bp.register_error_handler(
    CatalogItemNotFoundError, handle_not_found
)


@businesses_api_bp.errorhandler(CatalogValidationError)
def handle_invalid_catalog(error):
    return error_response("invalid_catalog", str(error), 400)


@businesses_api_bp.errorhandler(CatalogConflictError)
def handle_catalog_conflict(error):
    return error_response("conflict", str(error), 409)


def _json():
    return request.get_json(silent=True)


def _describe_time(moment) -> dict:
    return {
        "confirmed_at": moment.isoformat() if moment else None,
        # Old information counts as not known.
        "is_known": freshness_problem(moment) is None,
    }


def _describe_offer(offer: CatalogOffering) -> dict:
    return {
        "id": offer.id,
        "location_id": offer.location_id,
        "version": offer.version,
        "category": offer.category,
        "price_cents": offer.price_cents,
        "needs_met": offer.needs_met,
        "needs_not_met": offer.needs_not_met,
        "availability": offer.availability,
        **_describe_time(offer.confirmed_at),
    }


def _describe_location(item: LocationCatalog) -> dict:
    return {
        "id": item.location.id,
        "hours": {
            "version": item.location.hours_version,
            **describe_hours(item.hours),
            **_describe_time(item.location.hours_confirmed_at),
        },
        "offers": [_describe_offer(offer) for offer in item.offers],
    }


@businesses_api_bp.get("/<int:business_id>/catalog")
@requires(Permission.EDIT_CATALOG)
def show_catalog(business_id):
    membership = current_membership()

    return jsonify(
        {
            "business": describe_business(membership),
            "choices": {
                "categories": list_choices(CATEGORY_LABELS),
                "needs": list_choices(NEED_LABELS),
            },
            "fresh_days": current_app.config.get("CATALOG_FRESH_DAYS", 90),
            "today": find_today(membership.business).isoformat(),
            "locations": [
                _describe_location(item)
                for item in read_catalog(membership.business)
            ],
        }
    )


@businesses_api_bp.post("/<int:business_id>/catalog/offers")
@requires(Permission.EDIT_CATALOG)
@change_limit
def create_catalog_offer(business_id):
    """Add an offer. Repeating a request with the same ID is safe."""

    data = _json()
    offer, is_new = add_offer(
        current_membership().business,
        g.current_user.id,
        parse_id(data, "location_id"),
        parse_request_id(data),
        parse_offer(data),
    )

    return jsonify({"offer": _describe_offer(offer)}), 201 if is_new else 200


@businesses_api_bp.put("/<int:business_id>/catalog/offers/<int:offer_id>")
@requires(Permission.EDIT_CATALOG)
@change_limit
def update_catalog_offer(business_id, offer_id):
    """Replace an offer. The same values again only confirm it."""

    data = _json()
    offer = change_offer(
        current_membership().business,
        g.current_user.id,
        offer_id,
        parse_id(data, "version"),
        parse_offer(data),
    )

    return jsonify({"offer": _describe_offer(offer)})


@businesses_api_bp.delete("/<int:business_id>/catalog/offers/<int:offer_id>")
@requires(Permission.EDIT_CATALOG)
@change_limit
def remove_catalog_offer(business_id, offer_id):
    delete_offer(
        current_membership().business,
        g.current_user.id,
        offer_id,
        # Not everything on the way keeps the body of a DELETE.
        parse_id(
            {"version": request.args.get("version", type=int)}, "version"
        ),
    )

    return "", 204


@businesses_api_bp.put(
    "/<int:business_id>/catalog/locations/<int:location_id>/hours"
)
@requires(Permission.EDIT_CATALOG)
@change_limit
def update_catalog_hours(business_id, location_id):
    data = _json()
    business = current_membership().business
    item = change_hours(
        business,
        g.current_user.id,
        location_id,
        parse_id(data, "version"),
        parse_hours(data, find_today(business)),
    )

    return jsonify({"location": _describe_location(item)})
