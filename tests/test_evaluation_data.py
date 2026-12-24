from collections import Counter

import pytest

from evaluation.needs import grade, meets
from evaluation.town import load_places, load_questions, load_tips


PLACES = load_places()
QUESTIONS = load_questions()


def place(place_id):
    return next(p for p in PLACES if p.id == place_id)


def test_test_set_has_the_expected_size():
    assert len({p.id for p in PLACES}) == 60
    assert len({p.name for p in PLACES}) == 60
    assert len(load_tips()) >= 80
    assert len({q.id for q in QUESTIONS}) == 40
    assert Counter(q.held_out for q in QUESTIONS) == {
        False: 30,
        True: 10,
    }


def test_tips_are_about_known_places_and_do_not_disagree():
    known = {p.id: p for p in PLACES}

    for tip in load_tips():
        assert len(tip["text"]) <= 280
        assert not known[tip["place_id"]].facts & set(tip["denies"])


@pytest.mark.parametrize("question", QUESTIONS, ids=lambda q: q.id)
def test_grades_follow_from_the_needs(question):
    expected = {
        p.id: grade(
            p,
            question.firm_needs,
            question.soft_needs,
            question.asked_at,
        )
        for p in PLACES
    }

    assert question.grades == {
        place_id: value
        for place_id, value in expected.items()
        if value > 0
    }
    assert question.grades


@pytest.mark.parametrize(
    ("place_id", "time", "is_open"),
    (
        # Closes at 2 in the morning.
        ("larkmere-24", "fri 23:30", True),
        ("larkmere-24", "sat 01:59", True),
        ("larkmere-24", "sat 02:00", False),
        # Closed on Sunday, and Monday morning before opening.
        ("larkmere-12", "sun 12:00", False),
        ("larkmere-12", "mon 08:59", False),
        ("larkmere-12", "mon 09:00", True),
        # Open Wednesday to Sunday until 2, so also early on Monday.
        ("larkmere-57", "mon 01:00", True),
        ("larkmere-57", "tue 01:00", False),
    ),
)
def test_opening_hours(place_id, time, is_open):
    assert place(place_id).is_open(time) is is_open


def test_misleading_tips_do_not_count_as_facts():
    # "It is not quiet at all" and "This used to have outlets".
    assert not meets(place("larkmere-02"), {"fact": "quiet"}, "")
    assert not meets(place("larkmere-05"), {"fact": "outlets"}, "")
    assert meets(place("larkmere-01"), {"fact": "quiet"}, "")


def test_unknown_need_is_an_error():
    with pytest.raises(ValueError):
        meets(PLACES[0], {"unknown": 1}, "mon 09:00")
