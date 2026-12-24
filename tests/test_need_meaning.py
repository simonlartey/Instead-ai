"""The reader by meaning, with invented vectors and not the model."""

from collections import Counter
from math import hypot

import pytest

from app.demand.choices import CATEGORY_LABELS, Category
from app.needs import meaning
from app.needs.reading import Asks
from simulation.phrases import list_filled, list_sentences
from simulation.similarity import compare
from simulation.stories import Split


DIRECTIONS = {"food": 0, "books": 1, "chat": 2}
EXAMPLES = [
    (Category.MEALS, "food"),
    (Category.STUDY_SPACE, "books"),
    (None, "chat"),
]


def encode(text):
    vector = [0.01, 0.01, 0.01]

    for word in text.split():
        if word in DIRECTIONS:
            vector[DIRECTIONS[word]] += 1

    return [value / hypot(*vector) for value in vector]


@pytest.fixture
def read():
    return meaning.MeaningReader(encode, EXAMPLES)


def test_the_closest_group_of_examples_wins(read):
    reading = read("food for under $12")

    assert reading.asks == Asks.SOMETHING
    assert reading.category.value == Category.MEALS
    assert 0 < reading.category.sureness <= 1
    assert reading.max_price_cents.value == 1200


def test_two_equal_categories_are_not_sure(read):
    reading = read("something for $9")

    assert reading.asks == Asks.NOT_SURE
    assert reading.category is None
    assert reading.max_price_cents.value == 900
    assert read(" ").asks == Asks.NOT_SURE


def test_the_rules_have_a_small_vote(read):
    # The vectors alone see no difference here.
    assert read("lunch").category.value == Category.MEALS
    # A clear meaning is stronger than one known word.
    assert read("books books lunch").category.value == Category.STUDY_SPACE


def test_a_sentence_that_asks_for_nothing_has_no_details(read):
    reading = read("chat about $5")

    assert reading.asks == Asks.NOTHING
    assert reading.max_price_cents is None


def test_the_examples_start_with_the_tuning_sentences():
    sentences = [
        *list_sentences(Split.TUNING),
        *list_filled(Split.TUNING),
    ]

    examples = meaning.load_examples()

    assert examples[: len(sentences)] == [
        (phrase.category, phrase.text) for phrase in sentences
    ]
    assert examples[-len(CATEGORY_LABELS) :] == [*CATEGORY_LABELS.items()]


def test_the_examples_are_not_like_the_sentences_that_measure():
    examples = [text for _, text in meaning.load_examples()]
    counts = Counter(category for category, _ in meaning.load_examples())
    measured = [
        phrase.text
        for split in (Split.CHOOSING, Split.FINAL)
        for phrase in (*list_sentences(split), *list_filled(split))
    ]

    assert len(set(examples)) == len(examples)
    assert min(counts.values()) >= 35
    assert max(
        compare(example, text) for example in examples for text in measured
    ) < 0.45
