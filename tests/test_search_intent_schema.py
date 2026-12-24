import pytest

from app.models.soft_needs import find_soft_need
from app.schemas.search_intent import build_search_intent


def test_valid_needs_are_kept():
    intent = build_search_intent(
        "cheap vegan dinner nearby, open now",
        {
            "search_query": " vegan dinner ",
            "category": "restaurant",
            "price_levels": ["PRICE_LEVEL_INEXPENSIVE"],
            "preferences": ["vegan"],
            "max_distance_meters": 1200,
            "open_now": True,
        },
    )

    assert intent.search_query == "vegan dinner"
    assert intent.category == "restaurant"
    assert intent.price_levels == ("PRICE_LEVEL_INEXPENSIVE",)
    assert intent.soft_needs == ("vegan",)
    assert intent.max_distance_meters == 1200
    assert intent.open_now is True


@pytest.mark.parametrize(
    ("field", "value", "expected"),
    (
        ("price_levels", "cheap", ()),
        ("price_levels", ["cheap", 1, None], ()),
        ("max_distance_meters", 0, None),
        ("max_distance_meters", -5, None),
        ("max_distance_meters", 50001, None),
        ("max_distance_meters", True, None),
        ("max_distance_meters", "1200", None),
        ("max_distance_meters", 1200.5, None),
        ("open_now", "true", None),
        ("open_now", 1, None),
        ("open_now", False, None),
        ("preferences", "quiet", ()),
        ("preferences", [1, None, " ", "x" * 101], ()),
        ("category", "x" * 101, None),
        ("cuisine", ["thai"], None),
        ("search_query", "x" * 501, "tacos"),
    ),
)
def test_a_bad_field_is_left_out_and_the_rest_is_kept(
    field,
    value,
    expected,
):
    payload = {"cuisine": "mexican", "category": "restaurant"}
    intent = build_search_intent("tacos", payload | {field: value})

    assert getattr(intent, field) == expected
    assert intent.soft_needs == ()
    assert "mexican" == intent.cuisine or field == "cuisine"


def test_known_words_become_soft_needs_and_others_stay_text():
    intent = build_search_intent(
        "somewhere quiet",
        {
            "preferences": [
                "Quiet",
                "peaceful",
                "Wi-Fi",
                "large groups",
                "natural hair",
                "natural hair",
                "not quiet",
            ],
        },
    )

    assert intent.soft_needs == ("quiet", "wifi", "group_friendly")
    assert intent.preferences == ("natural hair", "not quiet")


@pytest.mark.parametrize(
    ("text", "need"),
    (
        ("study_friendly", "study_friendly"),
        ("gluten-free", "gluten_free"),
        ("  Open   late ", "late_night"),
        ("no wifi", None),
        ("celiac safe", None),
        ("", None),
    ),
)
def test_only_whole_phrases_name_a_need(text, need):
    assert find_soft_need(text) == need
