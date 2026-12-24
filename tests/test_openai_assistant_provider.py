from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.providers.assistant.openai_provider import (
    OpenAIAssistantProvider,
)


def build_provider(output_text: str):
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(
        output_text=output_text,
    )

    provider = OpenAIAssistantProvider(
        api_key="test-key",
        model="test-model",
        client=client,
    )

    return provider, client


def test_provider_requires_api_key():
    with pytest.raises(
        ValueError,
        match="OPENAI_API_KEY is required",
    ):
        OpenAIAssistantProvider(
            api_key="",
            model="test-model",
        )


def test_provider_requires_model():
    with pytest.raises(
        ValueError,
        match="ASSISTANT_MODEL is required",
    ):
        OpenAIAssistantProvider(
            api_key="test-key",
            model="",
        )


def test_parse_search_intent_returns_structured_intent():
    provider, client = build_provider(
        """
        {
          "search_query": "African restaurant",
          "category": "restaurant",
          "cuisine": "African",
          "price_levels": ["PRICE_LEVEL_INEXPENSIVE"],
          "preferences": ["affordable"],
          "max_distance_meters": 1600,
          "open_now": true
        }
        """
    )

    intent = provider.parse_search_intent(
        "Find affordable African food nearby"
    )

    assert intent.original_query == (
        "Find affordable African food nearby"
    )
    assert intent.search_query == "African restaurant"
    assert intent.category == "restaurant"
    assert intent.cuisine == "African"
    assert intent.price_levels == (
        "PRICE_LEVEL_INEXPENSIVE",
    )
    assert intent.preferences == ("affordable",)
    assert intent.max_distance_meters == 1600
    assert intent.open_now is True

    client.responses.create.assert_called_once()


def test_parse_search_intent_reads_json_in_a_code_block():
    provider, _ = build_provider(
        '```json\n{"search_query": "food", "open_now": true}\n```'
    )

    intent = provider.parse_search_intent("food open now")

    assert intent.search_query == "food"
    assert intent.open_now is True


def test_parse_search_intent_uses_safe_defaults():
    provider, _ = build_provider("{}")

    intent = provider.parse_search_intent(" coffee ")

    assert intent.original_query == " coffee "
    assert intent.search_query == "coffee"
    assert intent.category is None
    assert intent.cuisine is None
    assert intent.price_levels == ()
    assert intent.preferences == ()
    assert intent.max_distance_meters is None
    assert intent.open_now is None


def test_parse_search_intent_rejects_non_object_json():
    provider, _ = build_provider("[]")

    with pytest.raises(
        ValueError,
        match="must be a JSON object",
    ):
        provider.parse_search_intent("coffee")


def test_parse_search_intent_normalizes_invalid_field_types():
    provider, _ = build_provider(
        """
        {
          "search_query": 123,
          "category": [],
          "cuisine": false,
          "price_levels": "cheap",
          "preferences": null,
          "max_distance_meters": "nearby",
          "open_now": "yes"
        }
        """
    )

    intent = provider.parse_search_intent(" coffee ")

    assert intent.search_query == "coffee"
    assert intent.category is None
    assert intent.cuisine is None
    assert intent.price_levels == ()
    assert intent.preferences == ()
    assert intent.max_distance_meters is None
    assert intent.open_now is None


def test_generate_search_response_uses_compact_grounded_places():
    provider, client = build_provider(
        "Campus Cafe is the strongest match."
    )

    response = provider.generate_search_response(
        query="Find a quiet cafe",
        places=[
            {
                "id": "campus-cafe",
                "name": "Campus Cafe",
                "rating": 4.7,
                "review_count": 210,
                "price_level": 1,
                "distance_miles": 0.4,
                "photos": [
                    {
                        "name": "places/photo-reference",
                    }
                ],
                "phone": "(555) 010-1000",
                "website": "https://example.com",
                "maps_url": "https://maps.example.com",
            }
        ],
    )

    assert response == "Campus Cafe is the strongest match."

    call = client.responses.create.call_args.kwargs
    assistant_input = call["input"]
    instructions = call["instructions"]

    assert call["model"] == "test-model"
    assert call["store"] is False
    assert "campus-cafe" in assistant_input
    assert "Campus Cafe" in assistant_input
    assert '"rating": 4.7' in assistant_input
    assert '"distance_miles": 0.4' in assistant_input

    assert "photos" not in assistant_input
    assert "photo-reference" not in assistant_input
    assert "phone" not in assistant_input
    assert "(555) 010-1000" not in assistant_input
    assert "website" not in assistant_input
    assert "https://example.com" not in assistant_input
    assert "maps_url" not in assistant_input

    assert "Never infer" in instructions
    assert "quietness" in instructions
    assert "study suitability" in instructions
    assert "Wi-Fi" in instructions
    assert "official hotel star classification" in instructions
    assert "no more than four places" in instructions


def test_generate_search_response_handles_no_places_without_api_call():
    provider, client = build_provider(
        "This response should not be used."
    )

    response = provider.generate_search_response(
        query="Find a cafe",
        places=[],
    )

    assert response == (
        "I could not find any places matching your request."
    )

    client.responses.create.assert_not_called()


def test_continue_conversation_uses_history_and_places():
    provider, client = build_provider(
        "Campus Cafe has the higher rating."
    )

    response = provider.continue_conversation(
        history=[
            {
                "role": "user",
                "content": "Find quiet cafes",
            },
            {
                "role": "assistant",
                "content": "I found two options.",
            },
        ],
        message="Which one has the higher rating?",
        places=[
            {
                "id": "campus-cafe",
                "name": "Campus Cafe",
                "rating": 4.7,
                "phone": "(555) 010-1000",
                "photos": [{"name": "private-photo-data"}],
            }
        ],
    )

    assert response == "Campus Cafe has the higher rating."

    call = client.responses.create.call_args.kwargs

    assert "Find quiet cafes" in call["input"]
    assert "Which one has the higher rating?" in call["input"]
    assert "Campus Cafe" in call["input"]
    assert "campus-cafe" in call["input"]
    assert "(555) 010-1000" not in call["input"]
    assert "private-photo-data" not in call["input"]

    assert (
        "existing result set"
        in call["instructions"]
    )

    assert (
        "Do not perform or imply a new place search"
        in call["instructions"]
    )

    assert "Never infer" in call["instructions"]


def test_build_place_context_removes_unnecessary_fields():
    provider, _ = build_provider("Unused response")

    context = provider._build_place_context(
        [
            {
                "id": "campus-cafe",
                "name": " Campus Cafe ",
                "rating": 4.7,
                "open_now": False,
                "price_level": 0,
                "description": "   ",
                "tags": [" cafe ", "", 123],
                "phone": "(555) 010-1000",
                "website": "https://example.com",
                "maps_url": "https://maps.example.com",
                "photos": [{"name": "photo-reference"}],
            }
        ]
    )

    assert context == [
        {
            "id": "campus-cafe",
            "name": "Campus Cafe",
            "rating": 4.7,
            "price_level": 0,
            "open_now": False,
            "tags": ["cafe"],
        }
    ]


def test_provider_rejects_empty_output_text():
    provider, _ = build_provider("   ")

    with pytest.raises(
        ValueError,
        match="OpenAI returned an empty response",
    ):
        provider.generate_search_response(
            query="Find a cafe",
            places=[
                {
                    "name": "Campus Cafe",
                }
            ],
        )


def test_provider_rejects_missing_output_text():
    client = Mock()
    client.responses.create.return_value = SimpleNamespace()

    provider = OpenAIAssistantProvider(
        api_key="test-key",
        model="test-model",
        client=client,
    )

    with pytest.raises(
        ValueError,
        match="OpenAI returned an invalid text response",
    ):
        provider.generate_search_response(
            query="Find a cafe",
            places=[
                {
                    "name": "Campus Cafe",
                }
            ],
        )


def test_provider_limits_openai_wait_and_retries():
    provider = OpenAIAssistantProvider(
        api_key="test-key",
        model="test-model",
    )

    assert provider.client.timeout == 20.0
    assert provider.client.max_retries == 1


def test_openai_is_asked_not_to_store_responses():
    provider, client = build_provider('{"search_query": "cafe"}')
    places = [{"name": "Campus Cafe"}]

    provider.parse_search_intent("cafe")
    provider.generate_search_response("cafe", places)
    provider.continue_conversation([], "Which one?", places)

    calls = client.responses.create.call_args_list

    assert len(calls) == 3
    assert all(call.kwargs["store"] is False for call in calls)
