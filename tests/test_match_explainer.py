import pytest

from app.models.search_intent import SearchIntent
from app.providers.assistant.openai_provider import (
    OpenAIAssistantProvider,
)
from app.schemas.search import SearchRequest
from app.services.match_explainer import explain_match
from app.services.search_service import SearchService


def explain(place, **needs):
    return [
        (reason["status"], reason["text"])
        for reason in explain_match(
            place,
            SearchIntent(
                original_query="food",
                search_query="food",
                **needs,
            ),
        )
    ]


PRICE = {"price_levels": ("PRICE_LEVEL_MODERATE",)}
DISTANCE = {"max_distance_meters": 1609}


@pytest.mark.parametrize(
    ("place", "needs", "expected"),
    (
        ({"open_now": True}, {"open_now": True}, ("met", "Open now")),
        (
            {"open_now": False},
            {"open_now": True},
            ("not_met", "Closed now"),
        ),
        (
            {},
            {"open_now": True},
            ("unknown", "Opening hours: not confirmed"),
        ),
        (
            {"price_level": 2},
            PRICE,
            ("met", "Price $$, in your price range"),
        ),
        (
            {"price_level": 3},
            PRICE,
            ("not_met", "Price $$$, outside your price range"),
        ),
        ({}, PRICE, ("unknown", "Price: not confirmed")),
        (
            {"distance_miles": 0.4},
            DISTANCE,
            ("met", "0.40 miles away, within your limit of 1.00"),
        ),
        (
            {"distance_miles": 2.5},
            DISTANCE,
            ("not_met", "2.50 miles away, over your limit of 1.00"),
        ),
        ({}, DISTANCE, ("unknown", "Distance: not confirmed")),
        (
            {"rating": 4.6},
            {"minimum_rating": 4.5},
            ("met", "Rated 4.6, at least the 4.5 you asked for"),
        ),
        (
            {"rating": 4.1},
            {"minimum_rating": 4.5},
            ("not_met", "Rated 4.1, below the 4.5 you asked for"),
        ),
        (
            {},
            {"minimum_rating": 4.5},
            ("unknown", "Rating: not confirmed"),
        ),
        (
            {"types": ["vegan_restaurant"]},
            {"soft_needs": ("vegan",)},
            ("met", "Vegan: shown by its Google place type"),
        ),
        (
            {"hours_text": "Friday: 8:00 AM – 9:00 PM"},
            {"soft_needs": ("late_night",)},
            ("not_met", "Open late: no (Friday: 8:00 AM – 9:00 PM)"),
        ),
        (
            {"name": "Quiet Corner"},
            {"soft_needs": ("quiet",)},
            ("unknown", "Quiet: not confirmed"),
        ),
        (
            {},
            {"preferences": ("natural hair",)},
            ("unknown", "Natural hair: not confirmed"),
        ),
    ),
)
def test_each_need_has_one_reason(place, needs, expected):
    assert explain(place, **needs) == [expected]


def test_met_needs_come_first():
    assert [
        status
        for status, _ in explain(
            {"open_now": False, "price_level": 2},
            open_now=True,
            soft_needs=("wifi",),
            **PRICE,
        )
    ] == ["met", "not_met", "unknown"]


class Places:
    def search(self, query, latitude=None, longitude=None):
        return [
            {
                "id": "a",
                "name": "Cafe",
                "open_now": True,
                "match_reasons": ["Rated 4.5 from 20 reviews"],
            }
        ]


class Assistant:
    def __init__(self, **needs):
        self.needs = needs

    def parse_search_intent(self, query):
        return SearchIntent(
            original_query=query,
            search_query=query,
            **self.needs,
        )

    def generate_search_response(self, query, places):
        return ""


@pytest.mark.parametrize(
    ("needs", "reasons"),
    (
        ({"open_now": True}, [{"status": "met", "text": "Open now"}]),
        ({}, ["Rated 4.5 from 20 reviews"]),
    ),
)
def test_general_reasons_stay_only_without_needs(needs, reasons):
    result = SearchService(Places(), Assistant(**needs)).search(
        SearchRequest(query="cafe")
    )

    assert result["results"][0]["match_reasons"] == reasons


def test_the_assistant_sees_what_is_not_confirmed():
    context = OpenAIAssistantProvider._compact_place(
        {
            "match_reasons": [
                {"status": "unknown", "text": "Quiet: not confirmed"}
            ]
        }
    )

    assert context == {"match_reasons": ["Quiet: not confirmed"]}
