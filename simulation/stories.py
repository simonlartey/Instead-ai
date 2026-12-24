"""What people want in the towns, and which shops there are."""

from dataclasses import dataclass

from app.demand.choices import Category, Need, TimeWindow


ALL_WEEK = (0, 1, 2, 3, 4, 5, 6)
WEEKDAYS = (0, 1, 2, 3, 4)


@dataclass(frozen=True)
class Town:
    key: str
    name: str
    # Two points in the open sea.
    latitude: float
    longitude: float
    # Meters for one degree of longitude at this latitude.
    longitude_meters: int


TOWNS = {
    town.key: town
    for town in (
        Town("quillbrook", "Quillbrook (invented town)", 40.5, -58.0, 84_700),
        Town("fennimoor", "Fennimoor (invented town)", 42.0, -56.0, 82_800),
    )
}


@dataclass(frozen=True)
class Shop:
    """One offer at one place. None always means "not known"."""

    # Meters north and east of the center.
    place: tuple[int, int]
    price_cents: int | None
    # Weekdays, start and end. A weekday that is missing is not known.
    hours: tuple[tuple[tuple[int, ...], str | None, str | None], ...]
    met: tuple[Need, ...] = ()
    not_met: tuple[Need, ...] = ()
    is_available: bool | None = True
    confirmed_days_ago: int = 14
    hours_days_ago: int | None = 14


@dataclass(frozen=True)
class Case:
    """One need of a group of people in one town."""

    id: str
    town: str
    category: Category
    # The share of all events in both towns.
    share: float
    shops: tuple[Shop, ...] = ()
    time_window: TimeWindow | None = None
    # Days on which more people want it.
    busy_days: tuple[int, ...] = ()
    budget_cents: int | None = None
    needs: tuple[Need, ...] = ()
    # How many answers say "found", in percent. It is evidence and not
    # the truth, so some people are wrong.
    found_percent: int = 50


CASES = (
    # Late meals: the kitchens close early, or the late one costs more.
    Case(
        "late-meals-1",
        "quillbrook",
        Category.MEALS,
        0.12,
        (
            Shop((400, 300), 1400, ((ALL_WEEK, "11:00", "22:00"),)),
            Shop(
                (-900, 700),
                2800,
                (
                    ((3, 4, 5), "18:00", "02:00"),
                    ((0, 1, 2, 6), "18:00", "22:00"),
                ),
            ),
        ),
        time_window=TimeWindow.LATE_NIGHT,
        busy_days=(4, 5),
        budget_cents=2000,
        found_percent=12,
    ),
    Case(
        "late-meals-2",
        "fennimoor",
        Category.MEALS,
        0.07,
        (
            Shop((-300, 500), 1000, ((ALL_WEEK, "00:00", "00:00"),)),
            Shop((800, -200), 1600, ((ALL_WEEK, "11:00", "21:00"),)),
        ),
        time_window=TimeWindow.LATE_NIGHT,
        busy_days=(4, 5),
        budget_cents=2000,
        found_percent=85,
    ),
    # Enough of everything: many people ask, and nothing is missing.
    Case(
        "enough-1",
        "quillbrook",
        Category.COFFEE,
        0.16,
        (
            Shop(
                (150, -250),
                450,
                ((ALL_WEEK, "06:00", "17:00"),),
                met=(Need.OUTDOOR,),
            ),
            Shop((-500, 200), 500, ((ALL_WEEK, "07:00", "18:00"),)),
        ),
        time_window=TimeWindow.MORNING,
        busy_days=WEEKDAYS,
        budget_cents=1000,
        found_percent=90,
    ),
    Case(
        "enough-2",
        "quillbrook",
        Category.STUDY_SPACE,
        0.07,
        (
            Shop(
                (600, 100),
                0,
                ((ALL_WEEK, "08:00", "23:00"),),
                met=(Need.QUIET, Need.WIFI),
            ),
        ),
        time_window=TimeWindow.EVENING,
        needs=(Need.QUIET,),
        found_percent=88,
    ),
)
