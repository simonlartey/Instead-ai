import pytest

from app.models.search_intent import SearchIntent
from app.schemas.search import SearchFilters
from app.services.request_reader import (
    add_stated_needs,
    read_stated_needs,
    read_without_assistant,
)


@pytest.mark.parametrize(
    ("text", "meters"),
    (
        ("food within a mile", 1609),
        ("food within 1.5 miles of me", 2414),
        ("under half a mile away", 805),
        ("Coffee within 2 KM", 2000),
        ("within 500 meters", 500),
        ("a 10-minute walk", 800),
        ("within a 15 minute walk", 1200),
        ("more than a mile away", None),
        ("not within a mile", None),
        ("a mile of nachos", None),
        ("within 900 miles", None),
        ("within 5 minutes", None),
    ),
)
def test_distances_are_read(text, meters):
    assert read_stated_needs(text).max_distance_meters == meters


@pytest.mark.parametrize(
    ("text", "needs"),
    (
        ("Cheap food", SearchFilters(price_levels=(1,))),
        ("not a cheap place", SearchFilters()),
        ("open right now", SearchFilters(open_now=True)),
        ("it does not need to be open now", SearchFilters()),
        ("open late", SearchFilters()),
    ),
)
def test_price_and_hours_are_read(text, needs):
    assert read_stated_needs(text) == needs


def test_the_assistants_reading_wins():
    intent = SearchIntent(
        original_query="cheap food open now within a mile",
        search_query="food",
        price_levels=("PRICE_LEVEL_MODERATE",),
        max_distance_meters=1000,
    )
    completed = add_stated_needs(intent)

    assert completed.price_levels == ("PRICE_LEVEL_MODERATE",)
    assert completed.max_distance_meters == 1000
    assert completed.open_now is True


@pytest.mark.parametrize(
    ("query", "search_query"),
    (
        ("Vegan Food open now within a mile", "Vegan Food"),
        ("open now", "open now"),
    ),
)
def test_checked_needs_are_left_out_of_the_search_words(
    query,
    search_query,
):
    assert read_without_assistant(query).search_query == search_query
