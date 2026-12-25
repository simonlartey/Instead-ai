"""How trends and forecasts of weekly demand are scored."""

from app.demand.trends import Direction
from evaluation.trends import (
    Series,
    average_of,
    list_stories,
    list_trends,
    measure,
    same_as_last,
    smooth,
)
from simulation.stories import Split



def test_simple_forecasts():
    assert same_as_last([10, 20]) == 20
    assert average_of(2)([90, 10, 20]) == 15
    assert smooth(0.5)([10, 20, 40]) == 27.5


def test_a_forecast_never_sees_its_answer():
    series = Series("town", "meals", False, [20, 20, 20, 20, 50, 30])
    seen = []

    def forecast(weeks):
        seen.append(list(weeks))
        return 40

    errors = measure([series], forecast)

    assert seen == [[20, 20, 20, 20], [20, 20, 20, 20, 50]]
    assert errors == (10, 10)
    assert measure([series._replace(weeks=[1, 1])], forecast) is None


def test_trends_are_judged_in_every_week():
    series = Series("town", "meals", False, [40, 40, 40, 40, 90])

    assert list_trends([series]) == [Direction.STEADY, Direction.UP]


def test_each_story_is_scored_in_its_own_split():
    parts = [set(list_stories(split)) for split in Split]

    assert all(parts)
    assert not parts[0] & parts[1]
    assert not (parts[0] | parts[1]) & parts[2]
