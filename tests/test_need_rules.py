"""Reading a sentence by rules. These sentences are not in any split."""

import re

import pytest

from app.demand.choices import CATEGORY_WORDS, Category
from app.models.soft_needs import SOFT_NEEDS
from app.needs.reading import Asks
from app.needs.rules import read_by_rules
from app.needs.words import CATEGORIES, TELLING
from simulation.phrases import list_filled, list_sentences
from simulation.stories import Split


def value(found):
    return None if found is None else found.value


@pytest.mark.parametrize(
    ("text", "category"),
    (
        ("Lunch on the patio", "meals"),
        ("a LIBRARY, please", "study_space"),
        ("fix my bike", "repairs"),
        ("restaurnat for dinner", "meals"),
        # "Food store" says more than "food".
        ("a food store", "groceries"),
        ("a gym, not a yoga studio", "sports"),
    ),
)
def test_category(text, category):
    reading = read_by_rules(text)

    assert reading.asks == Asks.SOMETHING
    assert value(reading.category) == category
    assert 0 < reading.category.sureness <= 1


@pytest.mark.parametrize("text", ("", "zzz", "not pizza", "something nice"))
def test_not_sure(text):
    reading = read_by_rules(text)

    assert reading.asks == Asks.NOT_SURE
    assert reading.category is None


def test_a_sentence_that_asks_for_nothing():
    assert read_by_rules("the gym was closed").asks == Asks.NOTHING


@pytest.mark.parametrize(
    ("text", "cents"),
    (
        ("dinner under $12.50", 1250),
        ("dinner for twelve dollars", 1200),
        ("dinner, no more than 30 bucks", 3000),
        ("dinner for more than $30", None),
        ("dinner for 8", None),
        ("dinner for forty two dollars", 4200),
        ("dinner, thirty-five bucks", 3500),
        ("dinner for five dollars", 500),
    ),
)
def test_price(text, cents):
    assert value(read_by_rules(text).max_price_cents) == cents


@pytest.mark.parametrize(
    ("text", "window"),
    (
        ("dinner at 5 pm", "evening"),
        ("lunch at 12 pm", "afternoon"),
        ("food at 12 am", "late_night"),
        ("food at 5:59 am", "late_night"),
        ("coffee before 12 pm", "morning"),
        ("a taxi at 10 pm", "late_night"),
        ("a taxi at 25 pm", None),
        ("a film tonight", "evening"),
        ("a film", None),
    ),
)
def test_time(text, window):
    assert value(read_by_rules(text).time_window) == window


def test_days():
    assert value(read_by_rules("a film on Saturday").days) == "weekend"
    assert value(read_by_rules("a film this evening").days) == "today"
    assert read_by_rules("a film").days is None


@pytest.mark.parametrize(
    ("text", "needs"),
    (
        ("quiet cafe with wifi", ["quiet", "wifi"]),
        ("cafe, not quiet", []),
        ("dinner for ten", ["group_friendly"]),
        ("dinner for ten dollars", []),
        ("dinner for two", []),
        ("a gym for a week", []),
        ("a room for a team", ["group_friendly"]),
        ("dinner with no meat", ["vegetarian"]),
        ("send soup to my apartment", ["delivery"]),
        ("lunch for six people on a rooftop", ["group_friendly", "outdoor"]),
        ("lunch with two friends", []),
        ("a film with cheaper rates for students", ["student_discount"]),
    ),
)
def test_needs(text, needs):
    assert [found.value for found in read_by_rules(text).needs] == needs


@pytest.mark.parametrize(
    ("text", "excluded"),
    (
        ("dinner but not pizza", ["pizza"]),
        ("dinner, not a steak house", ["steak house"]),
        ("coffee without milk or music", ["milk"]),
        ("tea, I don’t like coffee", ["coffee"]),
        ("dinner for no more than $20", []),
        ("dinner, not over $20", []),
        ("no car, need a ride", []),
        ("beans instead of beef", ["beef"]),
        ("a cafe that is never crowded", ["crowded"]),
        ("shoes that don't take ages", ["ages"]),
    ),
)
def test_excluded(text, excluded):
    assert [
        found.value for found in read_by_rules(text).excluded
    ] == excluded


def test_the_words_for_categories_are_from_the_app_and_from_tuning():
    known = " ".join(
        [
            *(p.text for p in list_sentences(Split.TUNING)),
            *(p.text for p in list_filled(Split.TUNING)),
            *(word for _, words in CATEGORY_WORDS for word in words),
            *(word for words in SOFT_NEEDS.values() for word in words),
            *SOFT_NEEDS,
        ]
    ).lower()
    known = known.replace("_", " ")
    used = [
        word
        for words in (*CATEGORIES.values(), TELLING)
        for word in words
    ]

    assert not [
        word
        for word in used
        if not re.search(rf"\b{re.escape(word)}", known)
    ]
    assert CATEGORIES.keys() == set(Category)
