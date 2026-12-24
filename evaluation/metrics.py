from math import log2


def ndcg_at_k(
    ranked_grades: list[int],
    all_grades: list[int],
    k: int = 5,
) -> float:
    """
    Compare the first k results with the best possible order.

    1.0 means the best places came first, in the right order. Places
    graded 2 count three times as much as places graded 1.
    """

    best = _discounted_gain(sorted(all_grades, reverse=True)[:k])

    if best == 0:
        raise ValueError("A question needs a relevant place.")

    return _discounted_gain(ranked_grades[:k]) / best


def _discounted_gain(grades: list[int]) -> float:
    return sum(
        (2**grade - 1) / log2(position + 2)
        for position, grade in enumerate(grades)
    )


def firm_needs_met(results: list[list[bool]], k: int = 3) -> float:
    """
    Return the share of firm needs met by the first k results.

    Each result lists whether it meets each firm need. Missing results
    meet none of them.
    """

    if not results:
        return 0.0

    met = sum(sum(needs) for needs in results[:k])

    return met / (len(results[0]) * k)
