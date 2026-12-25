import pytest

from app.services.time_reader import read_time, split_time


TIMES = {
    "somewhere quiet to study past midnight": "past midnight",
    "open after midnight tonight": "past midnight tonight",
    "cafe open until 1 am": "until 1 AM",
    "cafe open till 1:30 a.m.": "until 1:30 AM",
    "a bar at 11 pm": "at 11 PM",
    "food late at night": "late at night",
    "a pharmacy open 24 hours": "24 hours",
    "a 24/7 gym": "24 hours",
    "open all night": "all night",
    "drinks tonight after 10": "after 10 PM tonight",
    "place open until 10": "until 10 PM",
    "late night study spot open until at least 11": "until 11 PM",
    "after 9 tomorrow morning": "tomorrow after 9 AM",
    "coffee tomorrow at 9 am": "tomorrow at 9 AM",
    "friday night until 2 am": "on Friday until 2 AM",
    "open at noon": "at noon",
    "gym before 7 am": "before 7 AM",
    "open from 2 to 4 pm": "from 2 PM to 4 PM",
    "open 10-2 pm on saturday": "on Saturday from 10 AM to 2 PM",
    "open 4 pm to midnight": "from 4 PM to midnight",
    "from 10 pm to 2 am": "from 10 PM to 2 AM",
    "karaoke tomorrow night": "tomorrow night",
    "laptop place on sunday afternoon": "on Sunday afternoon",
    "open on sunday": "on Sunday",
    "live music tonight": "tonight",
}


@pytest.mark.parametrize(("text", "words"), TIMES.items())
def test_plain_times_are_read(text, words):
    time = read_time(text)

    assert time is not None
    assert time.words == words


@pytest.mark.parametrize(
    "text",
    (
        "food open now",
        "within 10 minutes",
        "dinner for 12 on a budget",
        "a sandwich after 5 dollars",
        "a cafe that is not open past midnight",
        "coffee near me before my 9 am class",
        "ruby tuesday",
        "a midnight snack",
        "tables at 7",
        "pizza at 13 pm",
        "kids under 5",
        "today's special",
    ),
)
def test_other_words_are_not_a_time(text):
    assert read_time(text) is None


@pytest.mark.parametrize(
    ("text", "start", "end"),
    (
        ("past midnight", 0, 3),
        # The night of Friday goes on after midnight.
        ("friday after midnight", 24, 27),
        ("tomorrow until midnight", 24, 24),
        # Early on that day.
        ("friday at 1 am", 1, 1),
        ("from 10 pm to 2 am", 22, 26),
        ("from 10 to 2 pm", 10, 14),
    ),
)
def test_the_hours_of_a_time(text, start, end):
    time = read_time(text)

    assert round(time.start / 60) == start
    assert round(time.end / 60) == end


def test_the_other_words_stay():
    time, rest = split_time("quiet place to study with outlets tonight")

    assert time.words == "tonight"
    assert rest == "quiet place to study with outlets"
    assert split_time("a quiet place") == (None, "a quiet place")
