"""Replay a real search in Boston whose results were in a poor order."""

import json

import pytest

from app.models.conversation_action import ConversationAction
from app.models.conversation_decision import ConversationDecision
from app.models.search_filter_updates import SearchFilterUpdates
from app.providers.assistant.fake_conversation_decision_provider import (
    FakeConversationDecisionProvider,
)
from app.providers.assistant.fake_provider import (
    FakeAssistantProvider,
)
from app.schemas.search_intent import build_search_intent
from app.services.conversation_orchestrator import (
    ConversationOrchestrator,
)


FIRST_MESSAGE = "cheap food open now within a mile"
SECOND_MESSAGE = "something closer"
BOSTON = {"latitude": 42.3555, "longitude": -71.0565}
READING = {
    "search_query": "cheap food",
    "category": "restaurant",
    "price_levels": ["PRICE_LEVEL_INEXPENSIVE"],
    "max_distance_meters": 1609,
    "open_now": True,
}


def place(name, rating, reviews, miles, place_type, *types):
    return {
        "id": name,
        "name": name,
        "rating": rating,
        "review_count": reviews,
        "distance_miles": miles,
        "price_level": 1,
        "open_now": True,
        "primary_type": place_type,
        "category": place_type.replace("_", " ").title(),
        "types": [place_type, *types, "food"],
    }


# The types and review counts not shown on screen are assumptions.
PLACES = [
    place(
        "McDonald's",
        2.9,
        3613,
        1.8,
        "fast_food_restaurant",
        "hamburger_restaurant",
        "restaurant",
    ),
    place("Shah's Halal Food", 3.9, 451, 1.8, "halal_restaurant", "restaurant"),
    place("La Chiva", 4.2, 1304, 2.1, "colombian_restaurant", "restaurant"),
    place("Alexandria Pizza", 4.0, 544, 1.1, "pizza_restaurant", "restaurant"),
    place("South Street Diner", 4.1, 2000, 0.4, "diner", "restaurant"),
    place("7-Eleven", 3.4, 90, 0.3, "convenience_store", "store"),
    place("Bova's Bakery", 4.6, 3000, 0.7, "bakery", "store"),
]


class Places:
    def __init__(self, places):
        self.places = places
        self.requests = []

    def search(self, **request):
        self.requests.append(request)

        return self.places


class Assistant(FakeAssistantProvider):
    def parse_search_intent(self, query):
        return build_search_intent(query, READING)


class BrokenAssistant(FakeAssistantProvider):
    def parse_search_intent(self, query):
        raise json.JSONDecodeError("Expecting value", "```json", 0)


@pytest.fixture(params=(Assistant, BrokenAssistant))
def talk(app, signed_in_client, request):
    """Search and follow up, with and without a working assistant."""

    app.extensions["assistant_provider"] = request.param()

    def run(*messages, places=PLACES, decision=None):
        provider = Places(places)
        app.extensions["places_provider"] = provider
        app.extensions["conversation_orchestrator"] = (
            ConversationOrchestrator(
                FakeConversationDecisionProvider(decision)
            )
        )
        first = signed_in_client.post(
            "/api/v1/search",
            json={"query": messages[0], "location": BOSTON},
        ).get_json()
        answers = [first]

        for message in messages[1:]:
            response = signed_in_client.post(
                f"/api/v1/search/{first['search_id']}/continue",
                json={"message": message},
            )
            assert response.status_code == 200
            answers.append(response.get_json())

        return answers, provider.requests

    return run


def names(answer):
    return [result["name"] for result in answer["results"]]


def reasons(answer, name="South Street Diner"):
    [result] = [r for r in answer["results"] if r["name"] == name]

    return {reason["text"] for reason in result["match_reasons"]}


def test_the_first_search_keeps_to_the_mile(talk):
    [answer], [request] = talk(FIRST_MESSAGE)

    assert set(names(answer)) == {
        "South Street Diner",
        "7-Eleven",
        "Bova's Bakery",
    }
    assert reasons(answer) == {
        "Open now",
        "Price $, in your price range",
        "0.40 miles away, within the 1.00 mile limit",
    }
    assert request["radius_meters"] == 1609
    assert request["query"] == "cheap food"


def test_something_closer_tightens_the_mile_and_keeps_the_rest(talk):
    [_, closer], _ = talk(FIRST_MESSAGE, SECOND_MESSAGE)

    assert closer["filters"]["max_distance_meters"] == 804
    assert set(names(closer)) == {"South Street Diner", "7-Eleven"}
    assert reasons(closer) == {
        "Open now",
        "Price $, in your price range",
        "0.40 miles away, within the 0.50 mile limit",
    }


def test_the_answer_follows_the_order_of_the_results(talk):
    answers, _ = talk(FIRST_MESSAGE, SECOND_MESSAGE)
    texts = (answers[0]["assistant_response"], answers[1]["response"])

    assert texts[0].startswith(
        "I found 3 places open now, in your price range and "
        "within 1 mile. The first is "
    )

    for answer, text in zip(answers, texts, strict=True):
        positions = [text.index(name) for name in names(answer)]

        assert positions == sorted(positions)


def test_with_nothing_within_a_mile_the_closest_comes_first(talk):
    [answer], _ = talk(FIRST_MESSAGE, places=PLACES[:4])

    assert names(answer) == [
        "Alexandria Pizza",
        "Shah's Halal Food",
        "McDonald's",
        "La Chiva",
    ]
    assert answer["assistant_response"].startswith(
        "No place is within your distance. Showing the closest "
        "matches. The first is Alexandria Pizza (1.1 miles away"
    )


def test_a_wider_limit_from_the_assistant_is_not_used(talk):
    """The assistant answered "closer" with a limit of 6,000 meters."""

    [_, closer], _ = talk(
        FIRST_MESSAGE,
        "something closer that my friends will like",
        decision=ConversationDecision(
            action=ConversationAction.REFINE_RESULTS,
            filter_updates=SearchFilterUpdates(
                max_distance_meters=6000,
                removed=("open_now", "price_levels"),
            ),
        ),
    )

    assert closer["filters"]["max_distance_meters"] == 804
    assert reasons(closer) == {
        "Open now",
        "Price $, in your price range",
        "0.40 miles away, within the 0.50 mile limit",
    }


def test_cheaper_keeps_the_distance_and_hours(talk):
    [_, cheaper], _ = talk(
        "affordable or mid-range food open now within a mile",
        "cheaper please",
    )

    assert cheaper["filters"]["price_levels"] == [1]
    assert reasons(cheaper) == {
        "Open now",
        "Price $, in your price range",
        "0.40 miles away, within the 1.00 mile limit",
    }
