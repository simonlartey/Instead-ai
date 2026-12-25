"""The words that the rules know.

The words for categories come from the lists of the app and from the
tuning sentences, and a test checks that. The words for needs are common
ways to say each of them.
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

# fmt: off
NEEDS: dict[Need, tuple[str, ...]] = {
    Need.DELIVERY: ("deliver", "delivered", "delivery", "to my door"),
    Need.GROUP_FRIENDLY: (
        "big group", "our class", "our club", "our group", "our team",
        "whole class", "whole club", "whole family", "whole group",
        "whole team",
    ),
    Need.OUTDOOR: (
        "fresh air", "garden", "in the sun", "open air", "rooftop", "terrace",
    ),
    Need.OUTLETS: ("charge my", "plug in", "plug socket", "socket"),
    Need.QUIET: ("no noise", "silence", "without noise"),
    Need.STUDENT_DISCOUNT: (
        "student deal", "student offer", "student rate", "student ticket",
    ),
    Need.VEGETARIAN: (
        "meat free", "meatless", "no meat", "plant based", "tofu", "vegan",
        "veggie", "without meat",
    ),
    Need.WALKABLE: (
        "can walk", "on foot", "short walk", "walk to", "walking distance",
    ),
    Need.WIFI: ("get online",),
}

# fmt: on

for _need in Need:
    NEEDS[_need] = (
        *NEEDS.get(_need, ()),
        _need.replace("_", " "),
        *SOFT_NEEDS.get(_need, ()),
    )

# Words of sentences that tell something and ask for nothing.
TELLING = ("ate", "rain", "test", "thanks", "was", "won")

# Words that do not say what a sentence is about.
COMMON = {
    "about", "after", "all", "and", "any", "anyone", "anything", "anywhere",
    "are", "around", "been", "before", "but", "can", "close", "could",
    "does", "doing", "dollars", "early", "expensive", "find", "for", "from",
    "get", "good", "has", "have", "here", "how", "into", "its", "just",
    "late", "less", "looking", "max", "maximum", "more", "near", "nearby",
    "need", "not", "now", "off", "one", "open", "or", "our", "out", "over",
    "place", "please", "some", "somebody", "someone", "something",
    "somewhere", "still", "than", "that", "the", "their", "them", "then",
    "there", "these", "they", "thing", "this", "those", "time", "today",
    "tomorrow", "tonight", "too", "under", "until", "want", "was", "way",
    "what", "when", "where", "which", "while", "who", "will", "with",
    "without", "would", "you", "your",
}  # fmt: skip
