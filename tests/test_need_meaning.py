"""The reader by meaning, with invented vectors and not the model."""

import json
from collections import Counter
from math import hypot

import pytest

from app.demand.choices import CATEGORY_LABELS, Category
from app.needs.examples import NOTHING, digest_examples, load_examples
from app.needs.meaning import WEIGHTS, Classifier, MeaningReader
from app.needs.reading import Asks
from simulation.phrases import list_filled, list_sentences
from simulation.similarity import compare
from simulation.stories import Split


DIRECTIONS = {"food": 0, "books": 1, "chat": 2}
CLASSIFIER = Classifier(
    {
        "meals": (0, [3, 0, 0]),
        "study_space": (0, [0, 3, 0]),
        "nothing": (0, [0, 0, 3]),
    }
)


def encode(text):
    vector = [0.01, 0.01, 0.01]

    for word in text.split():
        if word in DIRECTIONS:
            vector[DIRECTIONS[word]] += 1

    return [value / hypot(*vector) for value in vector]


@pytest.fixture
def read():
    return MeaningReader(encode, CLASSIFIER)


def test_the_category_with_the_largest_share_wins(read):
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


def test_the_saved_weights_belong_to_these_examples():
    # If this fails, make them again with app/needs/training.py.
    saved = json.loads(WEIGHTS.read_text("utf-8"))
    assert saved["examples"] == digest_examples()

    classify = Classifier.load()
    assert classify.weights.keys() == {*Category, NOTHING}
    shares = classify([1 / 384**0.5] * 384)
    assert sum(shares.values()) == pytest.approx(1)
    assert min(shares.values()) > 0


def test_the_examples_start_with_the_tuning_sentences():
    sentences = [
        *list_sentences(Split.TUNING),
        *list_filled(Split.TUNING),
    ]

    examples = load_examples()

    assert examples[: len(sentences)] == [
        (phrase.category or NOTHING, phrase.text) for phrase in sentences
    ]
    assert examples[-len(CATEGORY_LABELS) :] == [*CATEGORY_LABELS.items()]


def test_the_examples_are_not_like_the_sentences_that_measure():
    examples = [text for _, text in load_examples()]
    counts = Counter(category for category, _ in load_examples())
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
