"""Eight kinds of story, and what is true in each of them.

This is the only place that knows the answers. The generator turns the
demand and the shops into the data of a town, and writes the answers to
other files. See simulation/files.py.
"""

from dataclasses import dataclass, field
from enum import StrEnum

from app.demand.choices import Category, Need, TimeWindow


class Split(StrEnum):
    """What a story is for. Each one is in one split only."""

    # For setting rules and numbers.
    TUNING = "tuning"
    # For choosing between methods.
    CHOOSING = "choosing"
    # Only for the final score.
    FINAL = "final"


class Truth(StrEnum):
    """
    Whether the shops of a town cover a need.

    An offer fits if everything about it is known and right: the
    category, the price, each need, and the opening hours on each of
    the days.
    """

    # An offer within 5 km fits.
    NO_GAP = "no_gap"
    # One fits, but only on some of the days or farther away.
    PARTIAL = "partial"
    # None fits, and that is known.
    GAP = "gap"
    # None fits for sure, and something is missing or old.
    UNKNOWN = "unknown"


NEARBY_METERS = 5_000

ALL_WEEK = (0, 1, 2, 3, 4, 5, 6)
WEEKDAYS = (0, 1, 2, 3, 4)
WEEKEND = (5, 6)
CLOSED = None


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
    story: str
    split: Split
    town: str
    category: Category
    truth: Truth
    # The share of all events in both towns.
    share: float
    shops: tuple[Shop, ...] = ()
    # What the sentences about it are called in simulation/phrases.
    subject: str = field(kw_only=True)
    time_window: TimeWindow | None = None
    # On which days people want it, and how much more on some of them.
    days: tuple[int, ...] = ALL_WEEK
    busy_days: tuple[int, ...] = ()
    budget_cents: int | None = None
    needs: tuple[Need, ...] = ()
    dollars: tuple[int, ...] = (10,)
    # How many answers say "found", in percent. It is evidence and not
    # the truth, so some people are wrong.
    found_percent: int = 50
    # The part of the need that nobody covers, in percent.
    unmet_percent: int = 0
    # A fixed, very small number of people instead of a share.
    few_people: int | None = None
    # Things that can happen to the events. See simulation/generate.py.
    happens: frozenset[str] = field(default_factory=frozenset)


_DAILY = ((ALL_WEEK, "09:00", "20:00"),)
_OFFICE = ((WEEKDAYS, "10:00", "18:00"), (WEEKEND, CLOSED, CLOSED))

CASES = (
    # Late meals: the kitchens close early, or the late one costs more.
    Case(
        "late-meals-1",
        "late_meals",
        Split.TUNING,
        "quillbrook",
        Category.MEALS,
        Truth.GAP,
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
        subject="late_food",
        time_window=TimeWindow.LATE_NIGHT,
        busy_days=(4, 5),
        budget_cents=2000,
        dollars=(10, 12, 15, 18),
        found_percent=12,
        unmet_percent=100,
    ),
    Case(
        "late-meals-2",
        "late_meals",
        Split.TUNING,
        "fennimoor",
        Category.MEALS,
        Truth.NO_GAP,
        0.07,
        (
            Shop((-300, 500), 1000, ((ALL_WEEK, "00:00", "00:00"),)),
            Shop((800, -200), 1600, ((ALL_WEEK, "11:00", "21:00"),)),
        ),
        subject="late_food",
        time_window=TimeWindow.LATE_NIGHT,
        busy_days=(4, 5),
        budget_cents=2000,
        dollars=(12, 15, 18),
        found_percent=85,
    ),
    # Enough of everything: many people ask, and nothing is missing.
    Case(
        "enough-1",
        "enough",
        Split.TUNING,
        "quillbrook",
        Category.COFFEE,
        Truth.NO_GAP,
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
        subject="coffee",
        time_window=TimeWindow.MORNING,
        busy_days=WEEKDAYS,
        budget_cents=1000,
        dollars=(6, 7, 8),
        found_percent=90,
    ),
    Case(
        "enough-2",
        "enough",
        Split.TUNING,
        "quillbrook",
        Category.STUDY_SPACE,
        Truth.NO_GAP,
        0.07,
        (
            Shop(
                (600, 100),
                0,
                ((ALL_WEEK, "08:00", "23:00"),),
                met=(Need.QUIET, Need.WIFI),
            ),
        ),
        subject="quiet_study",
        time_window=TimeWindow.EVENING,
        needs=(Need.QUIET,),
        found_percent=88,
    ),
    Case(
        "enough-3",
        "enough",
        Split.TUNING,
        "fennimoor",
        Category.SPORTS,
        Truth.NO_GAP,
        0.05,
        (
            Shop(
                (700, 600),
                1500,
                ((ALL_WEEK, "05:00", "23:00"),),
                met=(Need.STUDENT_DISCOUNT,),
            ),
        ),
        subject="gym",
        time_window=TimeWindow.MORNING,
        budget_cents=2000,
        dollars=(18, 20),
        found_percent=85,
    ),
    # A pattern in time: weekends, a season, two lost days and a spike.
    Case(
        "pattern-1",
        "pattern",
        Split.TUNING,
        "fennimoor",
        Category.ENTERTAINMENT,
        Truth.NO_GAP,
        0.12,
        (
            Shop(
                (200, 900),
                1100,
                ((ALL_WEEK, "13:00", "23:30"),),
                met=(Need.GROUP_FRIENDLY,),
            ),
        ),
        subject="film",
        time_window=TimeWindow.EVENING,
        busy_days=(4, 5, 6),
        budget_cents=2000,
        dollars=(12, 14, 16),
        found_percent=80,
        happens=frozenset({"season", "spike"}),
    ),
    # Groceries: far away, there, or never delivered.
    Case(
        "groceries-1",
        "groceries",
        Split.CHOOSING,
        "fennimoor",
        Category.GROCERIES,
        Truth.PARTIAL,
        0.07,
        (
            Shop((500, -600), 3800, _DAILY),
            Shop((7000, 6000), 1600, _DAILY),
        ),
        subject="import_groceries",
        budget_cents=2000,
        dollars=(16, 18, 20),
        found_percent=30,
        unmet_percent=50,
    ),
    Case(
        "groceries-2",
        "groceries",
        Split.CHOOSING,
        "quillbrook",
        Category.GROCERIES,
        Truth.NO_GAP,
        0.05,
        (
            Shop(
                (-700, -400),
                1500,
                ((ALL_WEEK, "08:00", "23:00"),),
                not_met=(Need.DELIVERY,),
            ),
        ),
        subject="basic_groceries",
        time_window=TimeWindow.EVENING,
        budget_cents=2000,
        dollars=(16, 18, 20),
        found_percent=85,
    ),
    Case(
        "groceries-3",
        "groceries",
        Split.CHOOSING,
        "quillbrook",
        Category.GROCERIES,
        Truth.GAP,
        0.05,
        (
            Shop(
                (1200, 300),
                1900,
                ((ALL_WEEK, "09:00", "21:00"),),
                not_met=(Need.DELIVERY,),
            ),
        ),
        subject="grocery_delivery",
        budget_cents=3500,
        needs=(Need.DELIVERY,),
        dollars=(25, 30, 35),
        found_percent=8,
        unmet_percent=100,
    ),
    # Not enough to say anything: old, missing or empty, or few people.
    Case(
        "sparse-1",
        "sparse",
        Split.CHOOSING,
        "quillbrook",
        Category.PERSONAL_CARE,
        Truth.UNKNOWN,
        0.03,
        (
            Shop((300, -800), 3000, _DAILY, confirmed_days_ago=400),
            Shop((-200, 900), 3200, (), hours_days_ago=None),
            Shop((900, 900), None, ((WEEKDAYS, "10:00", "18:00"),)),
        ),
        subject="nails",
        time_window=TimeWindow.AFTERNOON,
        budget_cents=3500,
        dollars=(30, 35),
        found_percent=45,
    ),
    Case(
        "sparse-2",
        "sparse",
        Split.CHOOSING,
        "fennimoor",
        Category.TRANSPORT,
        Truth.UNKNOWN,
        0.03,
        subject="rides",
        time_window=TimeWindow.AFTERNOON,
        budget_cents=3500,
        dollars=(25, 30),
        found_percent=20,
    ),
    Case(
        "sparse-3",
        "sparse",
        Split.CHOOSING,
        "quillbrook",
        Category.SPORTS,
        Truth.GAP,
        0.0,
        (Shop((400, 1500), 2500, ((ALL_WEEK, "06:00", "16:00"),)),),
        subject="climbing",
        time_window=TimeWindow.EVENING,
        budget_cents=3500,
        dollars=(30, 35),
        found_percent=0,
        unmet_percent=100,
        few_people=3,
    ),
    # Repairs: the same shops, on weekdays and at the weekend.
    Case(
        "repairs-1",
        "repairs",
        Split.FINAL,
        "quillbrook",
        Category.REPAIRS,
        Truth.NO_GAP,
        0.05,
        (Shop((-600, -900), 4000, _OFFICE), Shop((800, 100), 4500, _OFFICE)),
        subject="same_day_repair",
        time_window=TimeWindow.AFTERNOON,
        days=WEEKDAYS,
        budget_cents=5000,
        dollars=(46, 48, 50),
        found_percent=82,
    ),
    Case(
        "repairs-2",
        "repairs",
        Split.FINAL,
        "quillbrook",
        Category.REPAIRS,
        Truth.GAP,
        0.05,
        subject="weekend_repair",
        time_window=TimeWindow.AFTERNOON,
        days=WEEKEND,
        budget_cents=5000,
        dollars=(46, 48, 50),
        found_percent=10,
        unmet_percent=100,
    ),
    Case(
        "repairs-3",
        "repairs",
        Split.FINAL,
        "fennimoor",
        Category.REPAIRS,
        Truth.PARTIAL,
        0.03,
        (
            Shop(
                (-400, -300),
                4200,
                ((ALL_WEEK[:6], "09:00", "17:00"), ((6,), CLOSED, CLOSED)),
            ),
        ),
        subject="weekend_repair",
        time_window=TimeWindow.AFTERNOON,
        days=WEEKEND,
        budget_cents=5000,
        dollars=(46, 48, 50),
        found_percent=45,
        unmet_percent=50,
    ),
    # Messy delivery: late, repeated, mixed up, and people who stop.
    Case(
        "messy-1",
        "messy",
        Split.FINAL,
        "fennimoor",
        Category.SHOPPING,
        Truth.GAP,
        0.07,
        (
            Shop((100, 400), 1200, ((ALL_WEEK, "09:00", "17:00"),)),
            Shop((-800, 1100), 900, ((ALL_WEEK, "08:00", "17:30"),)),
        ),
        subject="supplies",
        time_window=TimeWindow.EVENING,
        budget_cents=3500,
        dollars=(15, 20, 25),
        found_percent=15,
        unmet_percent=100,
        happens=frozenset({"mixed_up", "stop", "one_person_repeats"}),
    ),
)

# Hand-written sentences about many things. Too few people want each of
# them to judge a gap, so only the sentences have answers.
NOISE = (
    (Split.TUNING, "quillbrook"),
    (Split.CHOOSING, "fennimoor"),
    (Split.FINAL, "quillbrook"),
)
