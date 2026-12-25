from app.demand.choices import Category, Need
from app.needs.grouping import Kind, Meaning, join_nearest
from tests.need_helpers import point


MEALS = Kind(Category.MEALS, ())
NO_MEAT = Kind(Category.MEALS, (Need.VEGETARIAN,))


def group(*items, groups=None, close_enough=0.8):
    return join_nearest(
        [Meaning(kind, point(degrees)) for kind, degrees in items],
        [] if groups is None else groups,
        close_enough,
    )


def test_close_sentences_share_a_group():
    assert group((MEALS, 0), (MEALS, 90), (MEALS, 20), (MEALS, 80)) == [
        0,
        1,
        0,
        1,
    ]


def test_the_closest_group_wins():
    # 36 degrees is close enough to both.
    assert group((MEALS, 0), (MEALS, 60), (MEALS, 36)) == [0, 1, 1]


def test_only_the_same_kind_is_compared():
    coffee = Kind(Category.COFFEE, ())

    places = group((MEALS, 0), (coffee, 0), (NO_MEAT, 0), (MEALS, 0))

    assert places == [0, 1, 2, 0]


def test_groups_from_before_keep_their_place():
    groups = []
    group((MEALS, 0), (MEALS, 90), groups=groups)

    assert group((MEALS, 85), (MEALS, 180), groups=groups) == [1, 2]
    assert len(groups) == 3


def test_the_center_moves():
    # 50 degrees is too far from 0, but not from the center at 15.
    assert group((MEALS, 0), (MEALS, 50)) == [0, 1]
    assert group((MEALS, 0), (MEALS, 30), (MEALS, 50)) == [0, 0, 0]


def test_nothing_to_group():
    assert group() == []
