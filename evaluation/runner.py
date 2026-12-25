import hashlib
from dataclasses import dataclass
from statistics import mean, median
from time import perf_counter
from typing import Any, cast

import requests

from app.models.search_intent import SearchIntent
from app.providers.assistant.base import AssistantProvider
from app.providers.places.google_provider import GooglePlacesProvider
from app.schemas.search import SearchLocation, SearchRequest
from app.schemas.search_intent import build_search_intent
from app.services.search_service import SearchService
from evaluation.metrics import firm_needs_met, ndcg_at_k
from evaluation.needs import meets
from evaluation.town import CAMPUS, Place, Question, find_date


PRICE_LEVELS: dict[int | None, str] = {
    1: "PRICE_LEVEL_INEXPENSIVE",
    2: "PRICE_LEVEL_MODERATE",
    3: "PRICE_LEVEL_EXPENSIVE",
    4: "PRICE_LEVEL_VERY_EXPENSIVE",
}
TIMED_RUNS = 5

# Google also lists broader types for a place.
CAFE_TYPES = ("cafe", "food")
MEAL_TYPES = ("restaurant", "food")
SHOP_TYPES = ("store",)
BROADER_TYPES: dict[str, tuple[str, ...]] = {
    "bakery": ("food", "store"),
    "coffee_shop": CAFE_TYPES,
    "dessert_shop": ("food",),
    "tea_house": CAFE_TYPES,
    "diner": MEAL_TYPES,
    "salad_shop": MEAL_TYPES,
    "sandwich_shop": MEAL_TYPES,
    "barber_shop": ("hair_care",),
    "hair_salon": ("hair_care",),
    "asian_grocery_store": ("grocery_store", "food", "store"),
    "grocery_store": ("food", "store"),
    "supermarket": ("grocery_store", "food", "store"),
    "convenience_store": ("food", "store"),
    "book_store": SHOP_TYPES,
    "thrift_store": SHOP_TYPES,
    "cell_phone_store": SHOP_TYPES,
    "bicycle_store": SHOP_TYPES,
    "hiking_area": ("park",),
}


def google_types(place_type: str) -> list[str]:
    broader: tuple[str, ...]

    if place_type.endswith("_restaurant"):
        broader = MEAL_TYPES
    else:
        broader = BROADER_TYPES.get(place_type, ())

    return [
        place_type,
        *broader,
        "point_of_interest",
        "establishment",
    ]


class TownSession:
    """Answer Google requests with every place in the invented town."""

    def __init__(self, places: list[Place], asked_at: str) -> None:
        # A fixed, mixed order, so ties do not favor any kind of place.
        ordered = sorted(
            places,
            key=lambda place: hashlib.sha256(
                place.id.encode()
            ).hexdigest(),
        )
        self.places = [
            self._as_google_place(place, asked_at)
            for place in ordered
        ]

    def post(self, *args: Any, **kwargs: Any) -> "TownSession":
        return self

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return {"places": self.places}

    @staticmethod
    def _as_google_place(
        place: Place,
        asked_at: str,
    ) -> dict[str, Any]:
        return {
            "id": place.id,
            "displayName": {"text": place.name},
            "formattedAddress": "Larkmere",
            "location": {
                "latitude": place.latitude,
                "longitude": place.longitude,
            },
            "primaryType": place.type,
            "primaryTypeDisplayName": {"text": place.type_label},
            "types": google_types(place.type),
            "rating": place.rating,
            "userRatingCount": place.reviews,
            "priceLevel": PRICE_LEVELS.get(place.price),
            "currentOpeningHours": {
                "openNow": place.is_open(asked_at),
                "periods": place.periods(find_date(asked_at).date()),
            },
            "utcOffsetMinutes": 0,
        }


class PreparedAssistant(AssistantProvider):
    """Return the intent written in the test set, without any AI."""

    def __init__(self, question: Question) -> None:
        self.intent = build_search_intent(
            question.text,
            question.intent,
        )

    def parse_search_intent(self, query: str) -> SearchIntent:
        return self.intent

    def generate_search_response(
        self, query: str, places: list[dict[str, Any]]
    ) -> str:
        return ""

    def continue_conversation(
        self,
        history: list[dict[str, str]],
        message: str,
        places: list[dict[str, Any]],
    ) -> str:
        return ""


@dataclass(frozen=True)
class Score:
    question: Question
    ndcg: float
    firm_needs: float
    best_firm_needs: float
    milliseconds: float
    top: list[Place]


def score_question(question: Question, places: list[Place]) -> Score:
    latitude, longitude = CAMPUS
    service = SearchService(
        places_provider=GooglePlacesProvider(
            api_key="not-used",
            session=cast(
                requests.Session, TownSession(places, question.asked_at)
            ),
        ),
        assistant_provider=PreparedAssistant(question),
        clock=lambda: find_date(question.asked_at),
    )
    request = SearchRequest(
        query=question.text,
        location=SearchLocation(latitude, longitude),
    )
    times = []

    for _ in range(TIMED_RUNS):
        started = perf_counter()
        ranked = service.execute(request).ranked_places
        times.append((perf_counter() - started) * 1000)

    by_id = {place.id: place for place in places}
    results = [by_id[place["id"]] for place in ranked]

    def needs_met(place: Place) -> list[bool]:
        return [
            meets(place, need, question.asked_at)
            for need in question.firm_needs
        ]

    return Score(
        question=question,
        ndcg=ndcg_at_k(
            [question.grades.get(place.id, 0) for place in results],
            list(question.grades.values()),
        ),
        firm_needs=firm_needs_met(
            [needs_met(place) for place in results]
        ),
        # Few places meet every need, so 100% is often impossible.
        best_firm_needs=firm_needs_met(
            sorted(map(needs_met, places), key=sum, reverse=True)
        ),
        milliseconds=median(times),
        top=results[:5],
    )


def summarize(scores: list[Score]) -> dict[str, Any]:
    """Return the scores that a baseline keeps. Times are left out."""

    return {
        "ndcg_at_5": round(mean(s.ndcg for s in scores), 4),
        "firm_needs_top_3": round(
            mean(s.firm_needs for s in scores), 4
        ),
        "questions": {
            s.question.id: {
                "ndcg_at_5": round(s.ndcg, 4),
                "firm_needs_top_3": round(s.firm_needs, 4),
            }
            for s in scores
        },
    }
