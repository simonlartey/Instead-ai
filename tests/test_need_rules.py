"""Reading a sentence by rules. These sentences are not in any split."""

import re

import pytest

from app.demand.choices import CATEGORY_WORDS, NEED_LABELS, Category
from app.models.soft_needs import SOFT_NEEDS
from app.needs.reading import Asks
from app.needs.rules import read_by_rules
from app.needs.words import CATEGORIES, NEEDS, TELLING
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
    ),
)
def test_excluded(text, excluded):
    assert [
        found.value for found in read_by_rules(text).excluded
    ] == excluded


def test_the_rules_know_only_words_from_the_app_and_from_tuning():
    known = " ".join(
        [
            *(p.text for p in list_sentences(Split.TUNING)),
            *(p.text for p in list_filled(Split.TUNING)),
            *(word for _, words in CATEGORY_WORDS for word in words),
            *(word for words in SOFT_NEEDS.values() for word in words),
            *SOFT_NEEDS,
            *NEEDS,
            *NEED_LABELS.values(),
        ]
    ).lower()
    known = known.replace("_", " ")
    used = [
        word
        for words in (*CATEGORIES.values(), *NEEDS.values(), TELLING)
        for word in words
    ]

    assert not [
        word
        for word in used
        if not re.search(rf"\b{re.escape(word)}", known)
    ]
    assert CATEGORIES.keys() == set(Category)
