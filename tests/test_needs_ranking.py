import pytest

from app.models.search_intent import SearchIntent
from app.services.place_relevance_ranker import PlaceRelevanceRanker


def place(name, place_type="cafe", **details):
    return {
        "name": name,
        "category": place_type.replace("_", " "),
        "primary_type": place_type,
        "types": [place_type],
        "rating": 4.5,
        "review_count": 100,
        "distance_miles": 0.5,
        **details,
    }


def rank(places, query="cafe", **intent):
    ranked = PlaceRelevanceRanker().rank(
        query,
        places,
        intent=SearchIntent(
            original_query=query,
            search_query=query,
            **intent,
        ),
    )

    return [place["name"] for place in ranked]


def test_a_met_need_beats_an_unknown_one_and_a_missed_one():
    places = [
        place("Missed", price_level=3, rating=5.0),
        place("Unknown", rating=4.9),
        place("Met", price_level=1),
    ]

    assert rank(
        places,
        price_levels=("PRICE_LEVEL_INEXPENSIVE",),
    ) == ["Met", "Unknown", "Missed"]


def test_closed_places_come_last_when_the_user_wants_to_go_now():
    places = [
        place(
            "Closed",
            open_now=False,
            price_level=1,
            distance_miles=0.1,
        ),
        place(
            "Open",
            open_now=True,
            price_level=4,
            distance_miles=5.0,
        ),
    ]
    needs = {
        "price_levels": ("PRICE_LEVEL_INEXPENSIVE",),
        "max_distance_meters": 800,
    }

    assert rank(places, open_now=True, **needs) == ["Open", "Closed"]
    assert rank(places, **needs) == ["Closed", "Open"]


def test_the_right_kind_of_place_counts_as_a_need():
    places = [
        place("Good Salon", "hair_salon", rating=5.0),
        place("Corner Drugs", "pharmacy"),
    ]

    assert rank(
        places,
        query="medicine",
        category="pharmacy",
    ) == ["Corner Drugs", "Good Salon"]


@pytest.mark.parametrize(
    ("kind", "place_type", "matches"),
    (
        ("restaurant", "ramen_restaurant", True),
        ("coffee shop", "cafe", True),
        ("study space", "library", True),
        ("grocery store", "book_store", False),
        ("restaurant", "food_store", False),
        (None, "cafe", False),
    ),
)
def test_kind_of_place(kind, place_type, matches):
    ranker = PlaceRelevanceRanker()

    assert ranker._is_kind(place("Place", place_type), kind) is matches


def test_a_name_does_not_prove_a_need():
    places = [
        place("Quiet Study Corner", rating=4.0),
        place("The Roastery", rating=4.8),
    ]

    assert rank(
        places,
        query="quiet cafe",
        soft_needs=("quiet",),
    ) == ["The Roastery", "Quiet Study Corner"]


def test_a_met_soft_need_helps():
    places = [
        place("Diner", "restaurant", rating=4.9),
        place(
            "Green Table",
            "restaurant",
            types=["restaurant", "vegan_restaurant"],
        ),
    ]

    assert rank(
        places,
        query="dinner",
        soft_needs=("vegan",),
    ) == ["Green Table", "Diner"]


def test_one_perfect_review_does_not_win():
    places = [
        place("New", rating=5.0, review_count=1),
        place("Trusted", rating=4.7, review_count=400),
    ]

    assert rank(places) == ["Trusted", "New"]
