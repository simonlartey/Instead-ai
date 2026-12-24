from unittest.mock import Mock

import pytest

from app.models.conversation_action import ConversationAction
from app.models.conversation_decision import ConversationDecision
from app.models.search_filter_updates import SearchFilterUpdates
from app.models.search_intent import SearchIntent
from app.providers.assistant.fake_provider import (
    FakeAssistantProvider,
)
from app.schemas.search import SearchFilters
from app.schemas.search_intent import apply_filters, firm_needs


INTENT = SearchIntent(
    original_query="mid-range vegan dinner within a mile, open now",
    search_query="vegan dinner",
    price_levels=("PRICE_LEVEL_MODERATE",),
    max_distance_meters=1600,
    open_now=True,
    soft_needs=("vegan",),
)


def follow_up(updates, filters=SearchFilters(), intent=INTENT):
    """Return the filters and intent after a follow-up."""

    updates = SearchFilterUpdates.from_dict(updates)
    filters = updates.apply(filters)

    return filters, apply_filters(
        updates.apply_to_intent(intent),
        filters,
    )


def test_a_cheaper_follow_up_keeps_the_other_needs():
    filters, intent = follow_up({"price_levels": [1]})

    assert filters == SearchFilters(price_levels=(1,))
    assert firm_needs(intent) == SearchFilters(
        price_levels=(1,),
        max_distance_meters=1600,
        open_now=True,
    )
    assert intent.soft_needs == ("vegan",)


def test_follow_ups_add_up():
    filters, intent = follow_up({"price_levels": [1]})
    filters, intent = follow_up(
        {"max_distance_meters": 800},
        filters,
        intent,
    )

    assert firm_needs(intent) == SearchFilters(
        price_levels=(1,),
        max_distance_meters=800,
        open_now=True,
    )


@pytest.mark.parametrize(
    "updates",
    (
        {"remove": ["open_now"]},
        # Not a wish for a closed place.
        {"open_now": False},
    ),
)
def test_a_removed_need_does_not_come_back(updates):
    filters, intent = follow_up(
        updates,
        SearchFilters(open_now=True),
    )

    assert filters.open_now is None
    assert firm_needs(intent).open_now is None
    assert firm_needs(intent).max_distance_meters == 1600


def test_an_empty_price_list_removes_the_price():
    _, intent = follow_up({"price_levels": []})

    assert firm_needs(intent).price_levels == ()


@pytest.mark.parametrize(
    "remove",
    ("open_now", ["parking"], [1, None, {}]),
)
def test_unknown_names_do_not_lose_the_other_changes(remove):
    updates = SearchFilterUpdates.from_dict(
        {"price_levels": [1], "remove": remove}
    )

    assert updates == SearchFilterUpdates(price_levels=(1,))


def test_filters_set_by_hand_win_over_the_request():
    intent = apply_filters(
        INTENT,
        SearchFilters(price_levels=(3, 4), minimum_rating=4.5),
    )

    assert firm_needs(intent) == SearchFilters(
        price_levels=(3, 4),
        open_now=True,
        minimum_rating=4.5,
        max_distance_meters=1600,
    )


class Assistant(FakeAssistantProvider):
    """Read every request as the same vegan dinner."""

    def __init__(self):
        self.parsed = []

    def parse_search_intent(self, query):
        self.parsed.append(query)

        return INTENT


class Places:
    def search(self, query, latitude=None, longitude=None):
        return [
            {
                "id": f"{level}-{distance}-{is_open}",
                "name": "Place",
                "price_level": level,
                "distance_miles": distance,
                "open_now": is_open,
            }
            for level in (1, 2)
            for distance in (0.5, 3.0)
            for is_open in (True, False)
        ]


def search_and_follow_up(app, client, *follow_ups):
    """Return the result IDs after a search and each follow-up."""

    app.extensions["assistant_provider"] = Assistant()
    app.extensions["places_provider"] = Places()
    data = client.post(
        "/api/v1/search",
        json={"query": INTENT.original_query},
    ).get_json()
    session_id = data["search_id"]
    results = [data]

    for updates in follow_ups:
        app.extensions["conversation_orchestrator"] = Mock(
            decide=Mock(
                return_value=ConversationDecision(
                    action=ConversationAction.REFINE_RESULTS,
                    filter_updates=SearchFilterUpdates.from_dict(
                        updates
                    ),
                )
            )
        )
        results.append(
            client.post(
                f"/api/v1/search/{session_id}/continue",
                json={"message": "follow-up"},
            ).get_json()
        )

    return [
        {place["id"] for place in data["results"]}
        for data in results
    ]


def test_needs_in_the_request_and_follow_ups_combine(app, signed_in_client):
    assert search_and_follow_up(
        app,
        signed_in_client,
        {"price_levels": [1]},
        {"remove": ["max_distance_meters"]},
        {"open_now": False},
    ) == [
        {"2-0.5-True"},
        {"1-0.5-True"},
        {"1-0.5-True", "1-3.0-True"},
        {
            "1-0.5-True",
            "1-3.0-True",
            "1-0.5-False",
            "1-3.0-False",
        },
    ]


def test_a_refined_search_is_not_interpreted_again(app, signed_in_client):
    search_and_follow_up(app, signed_in_client, {"price_levels": [1]})

    assert app.extensions["assistant_provider"].parsed == [
        INTENT.original_query
    ]
