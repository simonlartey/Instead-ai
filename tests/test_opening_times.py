"""The places are in Boston. December 24, 2026 is a Thursday."""

from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from app.models.search_intent import SearchIntent
from app.models.stated_time import TOMORROW, StatedTime
from app.providers.places.google_provider import GooglePlacesProvider
from app.services.answer_writer import write_answer
from app.services.match_explainer import explain_match
from app.services.opening_times import check_opening, read_opening_hours
from app.services.place_filter import PlaceFilter
from app.services.place_relevance_ranker import PlaceRelevanceRanker
from app.schemas.search_intent import firm_needs
from tests.opening_hours_helpers import (
    ALWAYS,
    CLOSED_WEEK,
    dated,
    every_day,
    weekly,
)


HOUR = 60
PAST_MIDNIGHT = StatedTime("past midnight", 0, 3 * HOUR)
AT_11_PM = StatedTime("at 11 PM", 23 * HOUR, 23 * HOUR + 1)
UNTIL_1_AM = StatedTime("until 1 AM", HOUR - 1, HOUR)
TOMORROW_AT_9 = StatedTime(
    "tomorrow at 9 AM", 9 * HOUR, 9 * HOUR + 1, TOMORROW
)
ALL_DAY = StatedTime("24 hours", 0, 24 * HOUR, is_all=True, from_now=True)
EVENING = "2026-12-24 17:25"
WINTER = -300


def utc(local, offset=WINTER):
    moment = datetime.fromisoformat(f"{local}:00+00:00").timestamp()

    return datetime.fromtimestamp(moment - offset * 60, timezone.utc)


def place(current=None, regular=None, offset=WINTER, **more):
    data = {"utcOffsetMinutes": offset}

    if current is not None:
        data["currentOpeningHours"] = current

    if regular is not None:
        data["regularOpeningHours"] = regular

    return {"opening_hours": read_opening_hours(data), **more}


def ask(wanted, now=EVENING, asked=None, offset=WINTER):
    return replace(
        wanted,
        asked_at=utc(asked or now, offset),
        checked_at=utc(now, offset),
    )


def is_open(wanted, current=None, regular=None, now=EVENING, asked=None):
    return check_opening(
        place(current, regular), ask(wanted, now, asked)
    ).is_open


@pytest.mark.parametrize(
    ("closes", "expected"),
    # 24 is midnight, and 26 is 2 AM on the next day.
    ((22, False), (24, False), (24.5, True), (26, True), (29, True)),
)
def test_past_midnight_means_open_after_it(closes, expected):
    hours = every_day("2026-12-24", 8, closes)

    assert is_open(PAST_MIDNIGHT, hours) is expected


def test_opening_early_is_not_past_midnight():
    assert not is_open(PAST_MIDNIGHT, every_day("2026-12-24", 5, 20))


@pytest.mark.parametrize(
    ("now", "expected"),
    (
        # Still the same night until 1 AM, when it closes.
        ("2026-12-25 00:30", True),
        ("2026-12-25 01:30", False),
        # The next night.
        ("2026-12-25 04:00", True),
    ),
)
def test_after_midnight_the_rest_of_the_night_counts(now, expected):
    # Cut off at the start of the day, as Google does.
    hours = dated(
        ("2026-12-25 00:00", "2026-12-25 01:00"),
        ("2026-12-25 08:00", "2026-12-26 01:00"),
    )

    assert is_open(PAST_MIDNIGHT, hours, now=now) is expected


def test_a_follow_up_keeps_the_night_that_was_meant():
    hours = dated(
        ("2026-12-25 00:00", "2026-12-25 02:00"),
        ("2026-12-25 08:00", "2026-12-25 20:00"),
    )
    tonight = StatedTime("tonight", 18 * HOUR, 26 * HOUR)

    assert is_open(
        tonight, hours, now="2026-12-25 00:10", asked="2026-12-24 23:50"
    )


@pytest.mark.parametrize(
    ("wanted", "closes", "expected"),
    (
        (AT_11_PM, 23, False),
        (AT_11_PM, 23.5, True),
        (UNTIL_1_AM, 24, False),
        # Closing at 1 AM is open until 1 AM.
        (UNTIL_1_AM, 25, True),
    ),
)
def test_clock_times(wanted, closes, expected):
    hours = every_day("2026-12-24", 8, closes)

    assert is_open(wanted, hours) is expected


def test_24_hours():
    week = every_day("2026-12-24", 0, 24)
    # A place that never closes, cut off after seven days.
    whole = dated(("2026-12-24 00:00", "2026-12-30 23:59"))
    whole["periods"][0]["close"]["truncated"] = True

    assert is_open(ALL_DAY, week)
    assert is_open(ALL_DAY, whole)
    assert is_open(ALL_DAY, regular=ALWAYS)
    assert not is_open(ALL_DAY, every_day("2026-12-24", 5, 24))
    assert is_open(PAST_MIDNIGHT, regular=ALWAYS)


def test_holiday_hours_win_over_the_regular_ones():
    regular = weekly(*((day, 9, day, 23) for day in range(7)))
    # Closed on December 25.
    holiday = dated(
        ("2026-12-24 09:00", "2026-12-24 15:00"),
        ("2026-12-26 09:00", "2026-12-26 23:00"),
    )

    assert is_open(TOMORROW_AT_9, regular=regular)
    assert not is_open(TOMORROW_AT_9, holiday, regular)


def test_the_regular_hours_are_used_after_seven_days():
    thursday = StatedTime("on Thursday at 9 AM", 540, 541, day=3)
    regular = weekly((4, 9, 4, 17))

    # This Thursday at 9 has passed, so it is the one after.
    assert is_open(thursday, every_day("2026-12-24", 10, 12), regular)
    assert is_open(thursday, every_day("2026-12-24", 9, 12)) is None


def test_hours_go_on_over_the_end_of_the_week():
    saturday_night = weekly((6, 20, 0, 3))

    assert is_open(
        PAST_MIDNIGHT, regular=saturday_night, now="2026-12-26 22:00"
    )
    assert not is_open(
        PAST_MIDNIGHT, regular=saturday_night, now="2026-12-27 22:00"
    )


@pytest.mark.parametrize("day", ("2026-03-07", "2026-10-31"))
def test_a_clock_change_does_not_move_the_hours(day):
    """The clock changes at 2 AM of the next day."""

    offset = -300 if day == "2026-03-07" else -240
    hours = place(
        regular=weekly(*((day, 9, day, 17) for day in range(7))),
        offset=offset,
    )

    def is_open_at(hour):
        wanted = replace(
            TOMORROW_AT_9, start=hour * HOUR, end=hour * HOUR + 1
        )

        return check_opening(
            hours, ask(wanted, f"{day} 20:00", offset=offset)
        ).is_open

    assert is_open_at(16)
    assert not is_open_at(17)


def test_a_closed_week_is_known_and_missing_hours_are_not():
    assert is_open(PAST_MIDNIGHT, CLOSED_WEEK) is False
    assert is_open(PAST_MIDNIGHT, {"openNow": True}) is None
    assert is_open(PAST_MIDNIGHT, {"periods": [{"open": {}}]}) is None
    assert is_open(PAST_MIDNIGHT) is None
    assert check_opening({}, ask(PAST_MIDNIGHT)).is_open is None


def reason(wanted, *hours, now=EVENING):
    intent = SearchIntent("study", "study", open_at=ask(wanted, now))
    [found] = explain_match(place(*hours), intent)

    return found["status"], found["text"]


def test_the_reasons_name_the_hours():
    until_2 = every_day("2026-12-24", 8, 26)
    from_8_pm = every_day("2026-12-24", 20, 26)
    until_5 = every_day("2026-12-24", 8, 17)

    assert reason(PAST_MIDNIGHT, until_2) == ("met", "Open until 2:00 AM")
    assert reason(PAST_MIDNIGHT, from_8_pm) == (
        "met",
        "Open from 8:00 PM to 2:00 AM",
    )
    assert reason(TOMORROW_AT_9, until_5) == (
        "met",
        "Open Friday from 8:00 AM to 5:00 PM",
    )
    assert reason(PAST_MIDNIGHT, None, ALWAYS) == ("met", "Open 24 hours")
    assert reason(PAST_MIDNIGHT, until_5) == (
        "not_met",
        "Not open past midnight",
    )
    assert reason(PAST_MIDNIGHT) == (
        "unknown",
        "Open past midnight: not known",
    )


def answer(*places):
    intent = SearchIntent("study", "study", open_at=ask(PAST_MIDNIGHT))
    result = PlaceFilter().apply_with_fallback(
        list(places), firm_needs(intent)
    )
    ranked = PlaceRelevanceRanker().rank(
        "study", result.places, intent=intent
    )

    return [item["name"] for item in ranked], write_answer(
        intent, result, ranked
    )


def test_the_answer_says_the_time():
    late = place(every_day("2026-12-24", 8, 26), name="Late", open_now=True)
    early = place(every_day("2026-12-24", 8, 20), name="Early", open_now=True)
    unclear = place(name="Unclear", open_now=True)

    assert answer(early, unclear, late) == (
        ["Late", "Unclear"],
        "I found 1 place open past midnight, and 1 more with details "
        "missing. The first is Late, then Unclear.",
    )
    assert answer(early, unclear)[1].startswith(
        "No place is confirmed to be open past midnight. Showing the "
        "closest matches."
    )
    assert answer(early) == (
        ["Early"],
        "No place is confirmed to be open past midnight. Showing the "
        "closest matches. It is Early.",
    )


def test_google_is_asked_for_the_hours_and_holidays_are_shown():
    session = Mock()
    session.post.return_value.json.return_value = {
        "places": [
            {
                "id": "library",
                "utcOffsetMinutes": WINTER,
                "currentOpeningHours": {
                    **every_day("2026-12-24", 9, 17),
                    "weekdayDescriptions": [
                        f"{day}: 9:00 AM – 1:00 PM"
                        for day in (
                            "Monday",
                            "Tuesday",
                            "Wednesday",
                            "Thursday",
                            "Friday",
                            "Saturday",
                            "Sunday",
                        )
                    ],
                },
                "regularOpeningHours": {
                    "weekdayDescriptions": ["Monday: 9:00 AM – 9:00 PM"]
                },
            }
        ]
    }
    [found] = GooglePlacesProvider("test-key", session=session).search("x")
    mask = session.post.call_args.kwargs["headers"]["X-Goog-FieldMask"]

    assert found["opening_hours"].dated
    assert found["hours_text"].endswith("1:00 PM")
    assert "places.currentOpeningHours.periods" in mask
    assert "places.regularOpeningHours.periods" in mask
