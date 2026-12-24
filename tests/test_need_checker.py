import pytest

from app.schemas.search import SearchFilters
from app.services.need_checker import (
    NeedStatus,
    check_firm_needs,
    check_soft_needs,
)


MET, NOT_MET, UNKNOWN = (
    NeedStatus.MET,
    NeedStatus.NOT_MET,
    NeedStatus.UNKNOWN,
)


@pytest.mark.parametrize(
    ("needs", "name", "field", "met", "not_met"),
    (
        ({"open_now": True}, "open_now", "open_now", True, False),
        ({"open_now": False}, "open_now", "open_now", False, True),
        ({"price_levels": (1, 2)}, "price", "price_level", 2, 3),
        ({"minimum_rating": 4.5}, "rating", "rating", 4.5, 4.4),
        # 1609 meters is just under one mile.
        (
            {"max_distance_meters": 1609},
            "distance",
            "distance_miles",
            0.9,
            1.0,
        ),
    ),
)
def test_each_need_is_met_not_met_or_unknown(
    needs,
    name,
    field,
    met,
    not_met,
):
    needs = SearchFilters(**needs)

    assert check_firm_needs({field: met}, needs) == {name: MET}
    assert check_firm_needs({field: not_met}, needs) == {name: NOT_MET}
    assert check_firm_needs({field: None}, needs) == {name: UNKNOWN}
    assert check_firm_needs({field: "?"}, needs) == {name: UNKNOWN}
    assert check_firm_needs({}, needs) == {name: UNKNOWN}


def test_only_needs_that_were_asked_for_are_checked():
    assert check_firm_needs({"open_now": True}, SearchFilters()) == {}


@pytest.mark.parametrize(
    ("need", "place", "status"),
    (
        ("vegan", {"primary_type": "vegan_restaurant"}, MET),
        ("vegetarian", {"types": ["vegan_restaurant"]}, MET),
        ("vegan", {"types": ["vegetarian_restaurant"]}, UNKNOWN),
        ("outdoor", {"types": ["park"]}, MET),
        ("outdoor", {"types": None}, UNKNOWN),
        # The type and name of a place do not show that it is quiet.
        (
            "quiet",
            {"primary_type": "library", "name": "Quiet Corner"},
            UNKNOWN,
        ),
    ),
)
def test_soft_needs_come_from_the_place_type(need, place, status):
    assert check_soft_needs(place, (need,)) == {need: status}


@pytest.mark.parametrize(
    ("hours", "status"),
    (
        ("Friday: 8:00 AM – 11:00 PM", MET),
        ("Friday: 5:00\u202fPM – 2:00\u202fAM", MET),
        ("Friday: 8:00 AM – 12:00 AM", MET),
        ("Friday: 6:00 PM – 6:00 AM", MET),
        ("Friday: 11:00 AM – 2:00 PM, 5:00 – 11:30 PM", MET),
        ("Friday: 11:00 AM – 2:00 PM, 5:00 – 9:00 PM", NOT_MET),
        ("Friday: Open 24 hours", MET),
        ("Friday: 8:00 AM – 10:30 PM", NOT_MET),
        ("Friday: 5:00 – 11:00 AM", NOT_MET),
        ("Friday: 8:00 AM – 12:00 PM", NOT_MET),
        ("Friday: Closed", NOT_MET),
        ("Hours unavailable", UNKNOWN),
        (None, UNKNOWN),
    ),
)
def test_late_night_comes_from_todays_hours(hours, status):
    checks = check_soft_needs({"hours_text": hours}, ("late_night",))

    assert checks == {"late_night": status}
