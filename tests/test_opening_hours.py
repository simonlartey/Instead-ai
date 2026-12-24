"""Weekday 0 is Monday. 2027-03-01 is one."""

from datetime import date, timedelta

import pytest

from app.catalog.facts import Answer, Fact, Reason
from app.catalog.hours import load_hours
from app.demand.choices import TIME_WINDOW_LABELS, WINDOW_HOURS
from tests.catalog_helpers import add_location
from tests.test_demand_api import add_community


MONDAY = date(2027, 3, 1)
SUNDAY = MONDAY + timedelta(days=6)
CLOSED_WEEK = {day: ["closed"] for day in range(7)}

ALL = Fact(Answer.YES, Reason.OPEN_ALL)
PART = Fact(Answer.YES, Reason.OPEN_PART)
TOO_SHORT = Fact(Answer.NO, Reason.OPEN_TOO_SHORT)
CLOSED = Fact(Answer.NO, Reason.CLOSED)
NOT_GIVEN = Fact(Answer.UNKNOWN, Reason.NOT_GIVEN)
OLD = Fact(Answer.UNKNOWN, Reason.OLD)


@pytest.fixture()
def ask(app):
    """Return a function that saves hours and asks about one window."""

    with app.app_context():
        area = add_community()

        def ask(day, window, hours, *, zone=None, **values):
            place = (
                add_community(f"Area in {zone}", time_zone=zone)
                if zone
                else area
            )
            location = add_location(place, hours=hours, **values)

            return load_hours([location])[location].is_open(day, window)

        yield ask


def test_the_windows_match_their_labels():
    assert WINDOW_HOURS.keys() == TIME_WINDOW_LABELS.keys()


@pytest.mark.parametrize(
    ("span", "window", "expected"),
    (
        ("06:00-12:00", "morning", ALL),
        ("09:00-17:00", "morning", PART),
        ("09:00-17:00", "afternoon", ALL),
        ("09:00-17:00", "evening", CLOSED),
        # An hour is enough, and a minute less is not.
        ("09:00-18:00", "evening", PART),
        ("09:00-17:59", "evening", TOO_SHORT),
        ("00:00-00:00", "late_night", PART),
        ("20:00-00:00", "late_night", PART),
    ),
)
def test_one_day(ask, span, window, expected):
    assert ask(MONDAY, window, {**CLOSED_WEEK, 0: [span]}) == expected


def test_two_openings_on_a_day_are_added(ask):
    hours = {**CLOSED_WEEK, 0: ["09:00-12:30", "16:30-17:00"]}

    assert ask(MONDAY, "afternoon", hours) == PART


def test_a_late_night_runs_until_the_next_morning(ask):
    hours = {**CLOSED_WEEK, 0: ["18:00-02:00"]}

    assert ask(MONDAY, "late_night", hours) == PART
    # The hours after midnight belong to the night of Monday.
    assert ask(MONDAY + timedelta(days=1), "late_night", hours) == CLOSED
    assert ask(MONDAY - timedelta(days=1), "late_night", hours) == CLOSED


def test_early_hours_of_the_next_day_count_for_the_night(ask):
    hours = {**CLOSED_WEEK, 1: ["04:00-10:00"]}

    assert ask(MONDAY, "late_night", hours) == PART


def test_a_night_can_run_into_the_next_morning(ask):
    hours = {**CLOSED_WEEK, 0: ["20:00-08:00"]}

    assert ask(MONDAY, "late_night", hours) == ALL
    assert ask(MONDAY + timedelta(days=1), "morning", hours) == PART


def test_a_night_can_run_into_the_next_week(ask):
    hours = {**CLOSED_WEEK, 6: ["22:00-08:00"]}

    assert ask(SUNDAY, "late_night", hours) == ALL
    assert ask(SUNDAY + timedelta(days=1), "morning", hours) == PART
    # Monday of the same week follows another Sunday.
    assert ask(MONDAY, "morning", hours) == PART
    assert ask(MONDAY, "late_night", hours) == CLOSED


def test_a_place_that_never_closes(ask):
    hours = {day: ["00:00-00:00"] for day in range(7)}

    for window in WINDOW_HOURS:
        assert ask(SUNDAY, window, hours) == ALL


def test_a_holiday_replaces_the_usual_hours(ask):
    hours = {day: ["09:00-23:30"] for day in range(7)}
    holiday = {"exceptions": {MONDAY: ["closed"]}}

    assert ask(MONDAY, "morning", hours, **holiday) == CLOSED
    assert ask(MONDAY + timedelta(days=7), "morning", hours, **holiday) == PART
    shorter = {"exceptions": {MONDAY: ["18:00-20:00"]}}
    assert ask(MONDAY, "evening", hours, **shorter) == PART
    # It also answers when the usual hours are not known.
    assert ask(
        MONDAY,
        "afternoon",
        {6: ["closed"]},
        exceptions={MONDAY: ["10:00-20:00"]},
    ) == ALL


def test_the_night_before_a_holiday_goes_on(ask):
    hours = {day: ["18:00-08:00"] for day in range(7)}
    holiday = {"exceptions": {MONDAY: ["closed"]}}

    assert ask(MONDAY, "morning", hours, **holiday) == PART
    assert ask(MONDAY, "evening", hours, **holiday) == CLOSED


def test_missing_hours_are_not_closed(ask):
    assert ask(MONDAY, "morning", {}) == NOT_GIVEN
    assert ask(MONDAY, "morning", {}, hours_age=None) == NOT_GIVEN
    # Only this weekday is missing.
    others = {day: ["closed"] for day in range(1, 7)}
    assert ask(MONDAY, "morning", others) == NOT_GIVEN
    assert ask(MONDAY + timedelta(days=2), "morning", others) == CLOSED


def test_a_missing_neighbor_day_can_change_the_answer(ask):
    # Sunday could have been open until Monday morning.
    hours = {day: ["closed"] for day in range(6)}
    assert ask(MONDAY, "morning", hours) == NOT_GIVEN

    # What is known is enough for a yes.
    assert ask(MONDAY, "morning", {0: ["06:00-12:00"]}) == ALL
    # Tuesday matters only for the night.
    known = {6: ["closed"], 0: ["closed"]}
    assert ask(MONDAY, "evening", known) == CLOSED
    assert ask(MONDAY, "late_night", known) == NOT_GIVEN


def test_old_hours_are_not_known(ask):
    for span in ("closed", "00:00-00:00"):
        hours = {day: [span] for day in range(7)}

        assert ask(MONDAY, "morning", hours, hours_age=91) == OLD
        assert ask(MONDAY, "morning", hours, hours_age=89) != OLD


@pytest.mark.parametrize(
    ("day", "hours_long"),
    # On these Sundays, the clock moves at 2:00.
    ((date(2027, 3, 13), 7), (date(2027, 11, 6), 9), (MONDAY, 8)),
)
def test_a_night_with_a_clock_change(app, day, hours_long):
    with app.app_context():
        location = add_location(
            add_community(), hours={d: ["00:00-00:00"] for d in range(7)}
        )
        hours = load_hours([location])[location]
        start, end = hours._read(day, WINDOW_HOURS["late_night"])

        assert end - start == timedelta(hours=hours_long)
        assert hours._measure(day, start, end) == (end - start, True)


def test_real_time_counts_when_the_clock_changes(ask):
    in_spring, in_fall = date(2027, 3, 13), date(2027, 11, 6)

    # 1:30 to 3:00 is only half an hour in spring.
    hours = {**CLOSED_WEEK, 6: ["01:30-03:00"]}
    assert ask(in_spring, "late_night", hours) == TOO_SHORT
    assert ask(in_fall, "late_night", hours) == PART

    # 1:30 to 2:15 is an hour and three quarters in the fall.
    hours = {**CLOSED_WEEK, 6: ["01:30-02:15"]}
    assert ask(in_fall, "late_night", hours) == PART
    assert ask(in_fall - timedelta(days=7), "late_night", hours) == TOO_SHORT

    # These times do not exist in spring, and nothing breaks.
    hours = {**CLOSED_WEEK, 6: ["02:10-02:50"]}
    assert ask(in_spring, "late_night", hours) == TOO_SHORT


def test_the_time_zone_of_the_area_counts(ask):
    hours = {day: ["09:00-17:00"] for day in range(7)}

    for zone in ("Asia/Tokyo", "America/Los_Angeles", "Asia/Kolkata"):
        assert ask(MONDAY, "afternoon", hours, zone=zone) == ALL

    # Arizona has no clock change on this day.
    hours = {**CLOSED_WEEK, 6: ["01:30-03:00"]}
    day = date(2027, 3, 13)
    assert ask(day, "late_night", hours, zone="America/Phoenix") == PART


def test_many_locations_are_loaded_together(app):
    with app.app_context():
        area = add_community()
        ids = [
            add_location(area, hours={0: [span]})
            for span in ("09:00-17:00", "closed")
        ]
        loaded = load_hours([*ids, 999])

        assert loaded.keys() == set(ids)
        assert loaded[ids[0]].week[0] != loaded[ids[1]].week[0]
