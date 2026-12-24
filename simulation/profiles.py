"""How large the towns are, and which days they cover.

Times are local and belong to a fixed calendar that ends on a Sunday.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


# Raise this when the same seed would give something else.
VERSION = 3

LAST_DAY = date(2027, 2, 28)
END = datetime.combine(LAST_DAY + timedelta(days=1), time())
# Events are kept for less than 30 days, so answers about people cover
# only the last weeks.
RECENT_DAYS = 21

MINIMUM_GROUP = 5


@dataclass(frozen=True)
class Profile:
    events: int
    weeks: int
    # Shops of the same kind for each one in a story.
    copies: int
    # How many people write each hand-written sentence.
    writers: int
    # Hand-written sentences of each split. None means all.
    sentences: int | None = None


PROFILES = {
    # Quick enough for every test run.
    "tiny": Profile(380, 3, 1, 1, sentences=14),
    "demo": Profile(12_000, 12, 4, 4),
    "bench": Profile(100_000, 12, 10, 10),
}
