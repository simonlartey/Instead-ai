"""The words that the rules know.

They come from the lists of the app and from the tuning sentences, and
a test checks that. The other sentences only measure how well this
works, so no word is added because of them.
"""

from app.demand.choices import CATEGORY_WORDS, Category, Need
from app.models.soft_needs import SOFT_NEEDS


CATEGORIES: dict[Category, tuple[str, ...]] = {
    Category.MEALS: (
        "burger", "dinner", "eat", "food", "hot", "kitchen", "lunch", "meal",
        "noodle", "starving", "table",
    ),
    Category.COFFEE: ("caffeine", "cappuccino", "espresso", "latte"),
    Category.GROCERIES: ("bean", "bulk", "cereal", "food store", "rice"),
    Category.SHOPPING: (
        "birthday present", "boot", "coat", "secondhand", "textbook",
    ),
    Category.PERSONAL_CARE: ("facial", "massage"),
    Category.REPAIRS: ("bent", "fix", "stopped", "strap", "battery"),
    Category.STUDY_SPACE: (
        "desk", "homework", "notes", "project", "read", "revise", "room",
        "whiteboard", "work",
    ),
    Category.SPORTS: (
        "badminton", "court", "exercise", "pool", "swim", "swimming",
        "treadmill", "weight",
    ),
    Category.ENTERTAINMENT: (
        "band", "board game", "concert", "film", "fun",
    ),
    Category.TRANSPORT: ("downtown", "transfer", "way home"),
    Category.OTHER: ("carry", "cat", "laundry", "sofa", "tutor"),
}  # fmt: skip

for _category, _known in CATEGORY_WORDS:
    CATEGORIES[_category] += _known

NEEDS: dict[Need, tuple[str, ...]] = {
    Need.DELIVERY: ("delivered", "delivery"),
    Need.GROUP_FRIENDLY: ("our group",),
    Need.OUTDOOR: ("in the sun",),
    Need.OUTLETS: ("plug in", "socket"),
    Need.QUIET: ("without noise",),
    Need.VEGETARIAN: ("no meat", "veggie"),
    Need.WALKABLE: ("walk to", "walking distance"),
    Need.WIFI: ("get online",),
}

for _need in Need:
    NEEDS[_need] = (
        *NEEDS.get(_need, ()),
        _need.replace("_", " "),
        *SOFT_NEEDS.get(_need, ()),
    )

# Words of sentences that tell something and ask for nothing.
TELLING = ("ate", "rain", "test", "thanks", "was", "won")
