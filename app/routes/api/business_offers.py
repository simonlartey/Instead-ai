"""The routes for the limited offers of a business."""

from datetime import datetime, timezone

from flask import g, jsonify, request

from app.businesses.access import current_membership, requires
from app.businesses.permissions import Permission
from app.demand.models import Community
from app.extensions import db
from app.offers.claims import count_taken
from app.offers.interest import describe_interest
from app.offers.models import LimitedOffer
from app.offers.results import (
    count_claims,
    count_told,
    is_too_early,
    read_results,
)
from app.offers.schemas import (
    OfferValidationError,
    parse_facts,
    read_id,
    read_version,
)
from app.offers.service import (
    OfferConflictError,
    OfferNotFoundError,
    change_draft,
    create_offer,
    list_locations,
    list_offers,
    take_step,
)
from app.offers.steps import REVIEW, Action, list_actions
from app.opportunities.reading import describe_need
from app.routes.api.business_catalog import change_limit
from app.routes.api.businesses import (
    businesses_api_bp,
    describe_business,
    error_response,
    handle_not_found,
)


businesses_api_bp.register_error_handler(OfferNotFoundError, handle_not_found)


@businesses_api_bp.errorhandler(OfferValidationError)
def handle_invalid_offer(error):
    return error_response("invalid_offer", str(error), 400)


@businesses_api_bp.errorhandler(OfferConflictError)
def handle_offer_conflict(error):
    return error_response("conflict", str(error), 409)


def describe_offers(offers: list[LimitedOffer]) -> list[dict]:
    interest = describe_interest(offers)
    taken = count_taken([offer.id for offer in offers])

    return [
        {
            **_describe(offer),
            "interested_at_least": interest[offer.id],
            # The exact number, because the business has to prepare for it.
            "places_taken": taken[offer.id],
        }
        for offer in offers
    ]


def describe_offer(offer: LimitedOffer) -> dict:
    return describe_offers([offer])[0]


def _describe(offer: LimitedOffer) -> dict:
    state = offer.state_at(datetime.now(timezone.utc))

    return {
        "id": offer.id,
        "version": offer.version,
        "state": state,
        "actions": list_actions(state),
        "opportunity_id": str(offer.need_id),
        "need": describe_need(offer),
        "location_id": offer.location_id,
        "title": offer.title,
        "details": offer.details,
        "price_cents": offer.price_cents,
        "capacity": offer.capacity,
        "interest_goal": offer.interest_goal,
        "runs_days": offer.runs_days,
        "review_note": offer.review_note,
        **{
            name: moment and moment.isoformat()
            for name in ("collects_until", "published_at", "ends_at")
            for moment in [getattr(offer, name)]
        },
    }


def _add_results(offers: list[LimitedOffer], minimum: int) -> list[dict]:
    """Put the people of each published offer beside it."""

    ids = [offer.id for offer in offers if offer.published_at is not None]
    told = count_told(ids, minimum)
    claims = count_claims(ids)

    return [
        {
            **described,
            # As on the page of its results. Empty if nobody could claim yet.
            "people": (
                {
                    "told_at_least": told[offer.id],
                    "claimed": claims[offer.id][0],
                    "came": claims[offer.id][1],
                }
                if offer.id in claims
                else None
            ),
        }
        for offer, described in zip(
            offers, describe_offers(offers), strict=True
        )
    ]


def _find_community() -> Community:
    return db.session.get_one(
        Community, current_membership().business.community_id
    )


def _read_facts(data) -> dict:
    return parse_facts(data, _find_community().minimum_group_size)


@businesses_api_bp.get("/<int:business_id>/offers")
@requires(Permission.MANAGE_OFFERS)
def show_offers(business_id):
    membership = current_membership()
    community = _find_community()

    return jsonify(
        {
            "business": describe_business(membership),
            "location_ids": list_locations(membership.business),
            "smallest_goal": community.minimum_group_size,
            # The town's midnight ends an offer, wherever the reader is.
            "time_zone": community.time_zone,
            "offers": _add_results(
                list_offers(membership.business), community.minimum_group_size
            ),
        }
    )


@businesses_api_bp.post("/<int:business_id>/offers")
@requires(Permission.MANAGE_OFFERS)
@change_limit
def create_limited_offer(business_id):
    """Add a draft. Repeating a request with the same ID is safe."""

    data = request.get_json(silent=True)
    offer, is_new = create_offer(
        current_membership().business,
        g.current_user.id,
        read_id(data, "opportunity_id"),
        read_id(data, "request_id"),
        _read_facts(data),
    )

    return jsonify({"offer": describe_offer(offer)}), 201 if is_new else 200


@businesses_api_bp.put("/<int:business_id>/offers/<int:offer_id>")
@requires(Permission.MANAGE_OFFERS)
@change_limit
def update_limited_offer(business_id, offer_id):
    data = request.get_json(silent=True)
    offer = change_draft(
        current_membership().business,
        g.current_user.id,
        offer_id,
        read_version(data),
        _read_facts(data),
    )

    return jsonify({"offer": describe_offer(offer)})


@businesses_api_bp.post("/<int:business_id>/offers/<int:offer_id>/actions")
@requires(Permission.MANAGE_OFFERS)
@change_limit
def move_limited_offer(business_id, offer_id):
    """Take one step, such as {"action": "publish", "version": 3}."""

    data = request.get_json(silent=True)
    version = read_version(data)

    # An admin has an own route. Here the two don't exist.
    if data.get("action") not in [*set(Action) - REVIEW]:
        raise OfferValidationError("Choose an action from the list.")

    offer = take_step(
        current_membership().business,
        g.current_user.id,
        offer_id,
        version,
        Action(data["action"]),
    )

    return jsonify({"offer": describe_offer(offer)})


@businesses_api_bp.get("/<int:business_id>/offers/<int:offer_id>/results")
@requires(Permission.MANAGE_OFFERS)
def show_results(business_id, offer_id):
    """Return what came of an offer that was published."""

    membership = current_membership()
    results = read_results(membership.business, offer_id)

    return jsonify(
        {
            "business": describe_business(membership),
            "smallest_group": _find_community().minimum_group_size,
            "offer": describe_offer(results.offer),
            "told_at_least": results.told_at_least,
            "claimed": results.claimed,
            "came": results.came,
            "need": {
                "before": results.before,
                "after": results.after,
                "is_too_early": is_too_early(results),
                "after_ready_on": results.after_ready_on.isoformat(),
            },
        }
    )
