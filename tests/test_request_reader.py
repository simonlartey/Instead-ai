import pytest

from app.models.search_filter_updates import SearchFilterUpdates
from app.models.search_intent import SearchIntent
from app.schemas.search import SearchFilters
from app.services.request_reader import (
    add_stated_needs,
    names_only_relative_needs,
    read_named_place,
    read_open_time,
    read_stated_needs,
    read_without_assistant,
    tighten,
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
        ("food on a tight budget", SearchFilters(price_levels=(1,))),
        ("not a cheap place", SearchFilters()),
        ("my budget is flexible", SearchFilters()),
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


@pytest.mark.parametrize(
    ("message", "expected"),
    (
        ("something closer", True),
        ("Anything cheaper?", True),
        ("closer and cheaper, please", True),
        ("closer to me", True),
        ("closer to the station", False),
        ("cheaper sushi", False),
        ("is it closer than the first one", False),
        ("not closer", False),
        ("thanks", False),
    ),
)
def test_plain_relative_follow_ups_are_recognized(message, expected):
    assert names_only_relative_needs(message) is expected


def change(message, places=(), updates=SearchFilterUpdates(), **needs):
    intent = SearchIntent("food", "food", **needs)

    return tighten(message, updates, intent, list(places))


def test_closer_without_a_limit_beats_the_first_place():
    updates = change("closer", [{"distance_miles": 1.0}])

    assert updates.max_distance_meters == 1608


def test_closer_without_any_distance_changes_nothing():
    assert not change("closer", [{"name": "Place"}]).has_updates()


def test_a_written_distance_is_used():
    updates = change(
        "closer, within 500 meters",
        max_distance_meters=1609,
    )

    assert updates.max_distance_meters == 500


def test_a_stricter_suggestion_is_kept():
    updates = change(
        "closer",
        updates=SearchFilterUpdates(max_distance_meters=1200),
        max_distance_meters=1609,
    )

    assert updates.max_distance_meters == 1200


@pytest.mark.parametrize(
    ("needs", "places", "levels"),
    (
        ({"price_levels": ("PRICE_LEVEL_EXPENSIVE",)}, (), (1, 2)),
        ({"price_levels": ("PRICE_LEVEL_INEXPENSIVE",)}, (), (1,)),
        ({}, ({"price_level": 3},), (1, 2)),
        ({}, (), (1,)),
    ),
)
def test_cheaper_means_a_lower_price(needs, places, levels):
    assert change("cheaper", places, **needs).price_levels == levels


def test_a_limit_that_should_tighten_is_not_removed():
    updates = change(
        "closer",
        updates=SearchFilterUpdates(removed=("max_distance_meters",)),
        max_distance_meters=1000,
    )

    assert updates == SearchFilterUpdates(max_distance_meters=500)


@pytest.mark.parametrize(
    ("message", "removed"),
    (
        ("closer with good music", ()),
        ("closer, it doesn't need to be open", ("open_now",)),
        ("something nice at any hour", ("open_now",)),
    ),
)
def test_other_needs_are_removed_only_when_asked(message, removed):
    updates = change(
        message,
        updates=SearchFilterUpdates(
            minimum_rating=4.0,
            removed=("open_now",),
        ),
        max_distance_meters=1000,
        open_now=True,
    )

    assert updates.removed == removed


@pytest.mark.parametrize(
    ("text", "name", "words"),
    (
        ("cafe near Logan Airport past midnight", "Logan Airport",
         "past midnight"),
        ("food close to Harvard Square at 11 pm", "Harvard Square",
         "at 11 PM"),
        ("a gym near 24 Hour Fitness", "24 Hour Fitness", None),
    ),
)
def test_a_time_is_kept_apart_from_a_named_place(text, name, words):
    open_at = read_open_time(text)

    assert read_named_place(text) == name
    assert (open_at.words if open_at else None) == words
