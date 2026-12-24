from copy import deepcopy

import pytest

from app.schemas.search import SearchFilters
from app.services.place_filter import PlaceFilter


def apply(places, **needs):
    return PlaceFilter().apply_with_fallback(
        places,
        SearchFilters(**needs),
    )


def ids(result):
    return [place["id"] for place in result.places]


def test_all_places_stay_without_needs():
    result = apply([{"id": "a"}, {"id": "b"}])

    assert ids(result) == ["a", "b"]
    assert result.mode == "exact"
    assert result.title is None
    assert result.message is None


def test_places_known_to_miss_a_need_are_left_out():
    places = [
        {"id": "fits", "price_level": 1, "open_now": True},
        {"id": "closed", "price_level": 1, "open_now": False},
        {"id": "expensive", "price_level": 4, "open_now": True},
    ]

    result = apply(places, price_levels=(1,), open_now=True)

    assert ids(result) == ["fits"]
    assert result.mode == "exact"


def test_an_unknown_detail_does_not_leave_a_place_out():
    places = [
        {"id": "fits", "price_level": 1},
        {"id": "unknown"},
        {"id": "expensive", "price_level": 4},
    ]

    result = apply(places, price_levels=(1,))

    assert ids(result) == ["fits", "unknown"]
    assert result.mode == "exact"


def test_an_unknown_detail_is_not_a_full_match():
    places = [
        {"id": "unknown"},
        {"id": "closed", "open_now": False},
    ]

    result = apply(places, open_now=True)

    assert ids(result) == ["unknown"]
    assert result.mode == "fallback"
    assert result.message == (
        "No place is confirmed to be open now. "
        "Showing the closest matches."
    )


@pytest.mark.parametrize(
    ("needs", "message"),
    (
        ({"open_now": True}, "No place is open now."),
        ({"price_levels": (1,)}, "No place is in your price range."),
        (
            {"max_distance_meters": 500},
            "No place is within your distance.",
        ),
        (
            {"minimum_rating": 4.5},
            "No place is at your minimum rating.",
        ),
        (
            {"open_now": True, "minimum_rating": 4.5},
            "No place is open now. "
            "No place is at your minimum rating.",
        ),
    ),
)
def test_the_message_names_the_missed_needs(needs, message):
    place = {
        "id": "misses",
        "open_now": False,
        "price_level": 3,
        "distance_miles": 2.0,
        "rating": 3.9,
    }

    result = apply([place], **needs)

    assert ids(result) == ["misses"]
    assert result.mode == "fallback"
    assert result.title == "No place is a full match"
    assert result.message == (
        f"{message} Showing the closest matches."
    )


def test_the_message_covers_needs_that_are_never_met_together():
    places = [
        {"id": "closed", "open_now": False, "price_level": 1},
        {"id": "expensive", "open_now": True, "price_level": 3},
    ]

    result = apply(places, open_now=True, price_levels=(1,))

    assert ids(result) == ["closed", "expensive"]
    assert result.message == (
        "No place is confirmed to be open now and in your price "
        "range. Showing the closest matches."
    )


def test_no_places_gives_an_empty_result():
    result = apply([], open_now=True)

    assert result.places == []
    assert result.mode == "empty"
    assert result.title == "No matching places found"


def test_the_places_are_not_changed():
    places = [{"id": "a", "open_now": False}]
    original = deepcopy(places)

    apply(places, open_now=True)

    assert places == original
