"""Makes the weights of the classifier from the examples.

    python -m app.needs.training > weights.json

It works only in the image of infra/needs, and is needed again after a
change of the examples or the model. The result is saved in the project,
so the reader starts at once and everyone has the same one.
"""

import json
from collections import Counter

import numpy as np

from app.needs.examples import digest_examples, load_examples
from app.needs.vectors import SentenceVectors


# Chosen on the choosing sentences. Higher keeps the weights smaller.
PENALTY = 0.001
STEPS = 300
SPEED = 4.0
MOMENTUM = 0.9


def fit(
    vectors: np.ndarray, categories: list[str]
) -> dict[str, list[float]]:
    """
    Fit a linear classifier (softmax regression) with small weights.

    Each category counts the same, however many examples it has. There
    is no chance in it, so the same examples give the same weights.
    """

    names = sorted(set(categories))
    counts = Counter(categories)
    right = np.array([[name == own for name in names] for own in categories])
    share = np.array([1 / counts[own] / len(names) for own in categories])
    inputs = np.hstack([np.ones((len(vectors), 1)), vectors])
    weights = np.zeros((inputs.shape[1], len(names)))
    # The first number of each category is free.
    penalty = np.full((inputs.shape[1], 1), PENALTY)
    penalty[0] = 0
    change = np.zeros_like(weights)

    for _ in range(STEPS):
        points = inputs @ weights
        shares = np.exp(points - points.max(axis=1, keepdims=True))
        shares /= shares.sum(axis=1, keepdims=True)
        slope = inputs.T @ ((shares - right) * share[:, None])
        change = MOMENTUM * change - SPEED * (slope + penalty * weights)
        weights += change

    return {
        name: [round(float(value), 4) for value in weights[:, number]]
        for number, name in enumerate(names)
    }


def main() -> None:
    encode = SentenceVectors()
    examples = load_examples()
    weights = fit(
        np.array([encode(text) for _, text in examples]),
        [category for category, _ in examples],
    )
    rows = ",\n".join(
        f"  {json.dumps(name)}: {json.dumps(row)}"
        for name, row in weights.items()
    )
    print(
        f'{{"examples": "{digest_examples()}", "categories": {{\n{rows}\n}}}}'
    )


if __name__ == "__main__":
    main()
