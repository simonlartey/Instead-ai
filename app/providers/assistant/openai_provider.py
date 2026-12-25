import json
from typing import Any

from openai import OpenAI

from app.models.search_intent import SearchIntent
from app.models.soft_needs import SOFT_NEEDS
from app.providers.assistant.base import AssistantProvider
from app.providers.assistant.json_reply import load_json_reply
from app.schemas.search_intent import (
    PRICE_LEVELS,
    build_search_intent,
)


ASSISTANT_PLACE_FIELDS = (
    "id",
    "name",
    "category",
    "address",
    "rating",
    "review_count",
    "price_level",
    "open_now",
    "distance_miles",
    "hours_text",
    "description",
    "tags",
    "match_reasons",
)


class OpenAIAssistantProvider(AssistantProvider):
    """OpenAI-backed assistant provider for grounded place search."""

    def __init__(
        self,
        api_key: str,
        model: str,
        client: Any | None = None,
    ):
        if not api_key:
            raise ValueError(
                "OPENAI_API_KEY is required for the OpenAI provider"
            )

        if not model:
            raise ValueError(
                "ASSISTANT_MODEL is required for the OpenAI provider"
            )

        self.client = client or OpenAI(
            api_key=api_key,
            timeout=20.0,
            max_retries=1,
        )
        self.model = model

    def parse_search_intent(
        self,
        query: str,
    ) -> SearchIntent:
        """Convert a natural-language query into structured search intent."""

        response = self.client.responses.create(
            model=self.model,
            store=False,
            instructions=(
                "Extract structured local-search intent from the user's "
                "request. Return only valid JSON with these keys: "
                "search_query, category, cuisine, price_levels, "
                "preferences, max_distance_meters, open_now, near_place. "
                "Use null for unknown scalar values and empty arrays for "
                "unknown list values. Include only needs that the user "
                "stated. "
                "price_levels may contain: "
                f"{', '.join(sorted(PRICE_LEVELS))}. "
                "max_distance_meters is a whole number. Use it only when "
                "the user limits the distance or the walking time. "
                "Words such as near or close to are not a limit. "
                "near_place is the place, area or address that the user "
                "names and wants to be in or near, such as Logan "
                "Airport. Leave it out of search_query. Use null when "
                "the user means where they are now. "
                "open_now is true only when the user wants to go now, "
                "today or tonight. Use null when the user names another "
                "time, such as past midnight or tomorrow, and leave that "
                "time out of preferences. "
                "For preferences, use these words when they fit: "
                f"{', '.join(SOFT_NEEDS)}. "
                "Write any other preference in a few plain words. Leave "
                "out anything the user does not want."
            ),
            input=query,
        )

        output_text = self._extract_output_text(response)
        payload = load_json_reply(output_text)

        return build_search_intent(query, payload)

    @staticmethod
    def _grounding_instructions() -> str:
        return (
            "Use only facts explicitly present in the supplied place "
            "results. Never infer an attribute from a place category, "
            "business name, rating, popularity, or price. In particular, "
            "do not infer quietness, noise level, study suitability, "
            "Wi-Fi, electrical outlets, atmosphere, safety, "
            "accessibility, official hotel star classification, or any "
            "other missing amenity or quality. A Google review rating is "
            "not an official hotel star classification. If a requested "
            "constraint cannot be verified from the supplied fields, say "
            "so clearly. Recommend no more than four places unless the "
            "user explicitly requests more. Be concise and do not repeat "
            "phone numbers, websites, map links, or raw metadata."
        )

    def generate_search_response(
        self,
        query: str,
        places: list[dict[str, Any]],
    ) -> str:
        """Generate a response using only retrieved place results."""

        if not places:
            return (
                "I could not find any places matching your request."
            )

        place_context = self._build_place_context(
            places
        )

        response = self.client.responses.create(
            model=self.model,
            store=False,
            instructions=(
                "Answer the user's local-search request. "
                f"{self._grounding_instructions()}"
            ),
            input=(
                f"User request:\n{query}\n\n"
                "Retrieved place results:\n"
                f"{json.dumps(place_context, ensure_ascii=False)}"
            ),
        )

        return self._extract_output_text(response)

    def continue_conversation(
        self,
        history: list[dict],
        message: str,
        places: list[dict],
    ) -> str:
        """Continue a conversation using existing grounded results."""

        place_context = self._build_place_context(
            places
        )

        response = self.client.responses.create(
            model=self.model,
            store=False,
            instructions=(
                "Continue the current local-search conversation using "
                "the existing result set. Do not perform or imply a new "
                "place search. "
                f"{self._grounding_instructions()}"
            ),
            input=(
                "Conversation history:\n"
                f"{json.dumps(history, ensure_ascii=False)}\n\n"
                "Retrieved place results:\n"
                f"{json.dumps(place_context, ensure_ascii=False)}\n\n"
                f"Latest user message:\n{message}"
            ),
        )

        return self._extract_output_text(response)

    @classmethod
    def _build_place_context(
        cls,
        places: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Return only factual fields needed by the assistant."""

        return [
            cls._compact_place(place)
            for place in places
            if isinstance(place, dict)
        ]

    @staticmethod
    def _compact_place(
        place: dict[str, Any],
    ) -> dict[str, Any]:
        """Remove fields that are unnecessary for assistant reasoning."""

        compact_place = {}

        for field in ASSISTANT_PLACE_FIELDS:
            value = place.get(field)

            if value is None:
                continue

            if isinstance(value, str):
                normalized_value = value.strip()

                if not normalized_value:
                    continue

                compact_place[field] = normalized_value
                continue

            if isinstance(value, (list, tuple)):
                normalized_items = [
                    item.strip()
                    for item in (
                        item.get("text")
                        if isinstance(item, dict)
                        else item
                        for item in value
                    )
                    if isinstance(item, str) and item.strip()
                ]

                if normalized_items:
                    compact_place[field] = normalized_items

                continue

            compact_place[field] = value

        return compact_place

    @staticmethod
    def _extract_output_text(response: Any) -> str:
        output_text = getattr(
            response,
            "output_text",
            None,
        )

        if not isinstance(output_text, str):
            raise ValueError(
                "OpenAI returned an invalid text response"
            )

        normalized_output = output_text.strip()

        if not normalized_output:
            raise ValueError(
                "OpenAI returned an empty response"
            )

        return normalized_output
