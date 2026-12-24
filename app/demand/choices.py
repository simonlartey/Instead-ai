"""The fixed values that a request or an event can hold.

Nothing a person or an AI model writes is stored in an event, so
every value comes from one of these lists. Sensitive ones, such as
health or religion, are left out on purpose.
"""

from datetime import time
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.search_intent import SearchIntent


class Category(StrEnum):
    MEALS = "meals"
    COFFEE = "coffee"
    GROCERIES = "groceries"
    SHOPPING = "shopping"
    PERSONAL_CARE = "personal_care"
    REPAIRS = "repairs"
    STUDY_SPACE = "study_space"
    SPORTS = "sports"
    ENTERTAINMENT = "entertainment"
    TRANSPORT = "transport"
    OTHER = "other"


class TimeWindow(StrEnum):
    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"
    LATE_NIGHT = "late_night"


class Need(StrEnum):
    DELIVERY = "delivery"
    GROUP_FRIENDLY = "group_friendly"
    OUTDOOR = "outdoor"
    OUTLETS = "outlets"
    QUIET = "quiet"
    STUDENT_DISCOUNT = "student_discount"
    VEGETARIAN = "vegetarian"
    WALKABLE = "walkable"
    WIFI = "wifi"


CURRENCY = "USD"

CATEGORY_LABELS = {
    Category.MEALS: "Food and meals",
    Category.COFFEE: "Coffee and tea",
    Category.GROCERIES: "Groceries",
    Category.SHOPPING: "Shops and supplies",
    Category.PERSONAL_CARE: "Personal care",
    Category.REPAIRS: "Repairs",
    Category.STUDY_SPACE: "Place to study or work",
    Category.SPORTS: "Sports and fitness",
    Category.ENTERTAINMENT: "Fun and events",
    Category.TRANSPORT: "Getting around",
    Category.OTHER: "Something else",
}

TIME_WINDOW_LABELS = {
    TimeWindow.MORNING: "Morning (6 AM to 12 PM)",
    TimeWindow.AFTERNOON: "Afternoon (12 to 5 PM)",
    TimeWindow.EVENING: "Evening (5 to 10 PM)",
    TimeWindow.LATE_NIGHT: "Late night (10 PM to 6 AM)",
}

# As in the labels. The last one ends on the next day.
WINDOW_HOURS = {
    TimeWindow.MORNING: (time(6), time(12)),
    TimeWindow.AFTERNOON: (time(12), time(17)),
    TimeWindow.EVENING: (time(17), time(22)),
    TimeWindow.LATE_NIGHT: (time(22), time(6)),
}

NEED_LABELS = {
    Need.DELIVERY: "Delivery",
    Need.GROUP_FRIENDLY: "Good for groups",
    Need.OUTDOOR: "Outdoor seating",
    Need.OUTLETS: "Power outlets",
    Need.QUIET: "Quiet",
    Need.STUDENT_DISCOUNT: "Student discount",
    Need.VEGETARIAN: "Vegetarian options",
    Need.WALKABLE: "Walking distance",
    Need.WIFI: "Wi-Fi",
}

# In cents.
BUDGET_LABELS = {
    1000: "Up to $10",
    2000: "Up to $20",
    3500: "Up to $35",
    5000: "Up to $50",
    10000: "Up to $100",
}

FORM_CHOICES = {
    "categories": CATEGORY_LABELS,
    "budgets": BUDGET_LABELS,
    "time_windows": TIME_WINDOW_LABELS,
    "needs": NEED_LABELS,
}

# Words in the category of a search. The first match wins, so the more
# exact ones come first.
CATEGORY_WORDS = (
    (Category.COFFEE, ("coffee", "cafe", "café", "tea", "espresso")),
    (Category.STUDY_SPACE, ("study", "library", "coworking")),
    (Category.GROCERIES, ("grocery", "groceries", "supermarket")),
    (Category.PERSONAL_CARE, ("barber", "barbershop", "salon", "nail", "spa")),
    (Category.REPAIRS, ("repair", "mechanic")),
    (Category.SPORTS, ("gym", "fitness", "sports", "yoga", "climbing")),
    (
        Category.ENTERTAINMENT,
        ("cinema", "movie", "theater", "music", "museum", "arcade", "bowling"),
    ),
    (Category.TRANSPORT, ("taxi", "bus", "bike", "airport", "parking")),
    (
        Category.MEALS,
        (
            "bakery",
            "bistro",
            "breakfast",
            "brunch",
            "burger",
            "deli",
            "dinner",
            "diner",
            "food",
            "lunch",
            "pizza",
            "restaurant",
            "sushi",
        ),
    ),
    (Category.SHOPPING, ("bookstore", "shop", "shopping", "store")),
)


def describe_search(intent: "SearchIntent") -> dict:
    """Return only the fixed values that a search clearly names."""

    words = (intent.category or "").lower().replace("_", " ").split()
    singular = {word.removesuffix("s") for word in words}
    category = next(
        (
            category
            for category, names in CATEGORY_WORDS
            if not singular.isdisjoint(
                name.removesuffix("s") for name in names
            )
        ),
        Category.OTHER,
    )

    return {
        "category": category,
        "time_window": (
            TimeWindow.LATE_NIGHT
            if "late_night" in intent.soft_needs
            or (intent.open_at is not None and intent.open_at.is_late)
            else None
        ),
        "needs": sorted(set(Need) & set(intent.soft_needs)),
    }
