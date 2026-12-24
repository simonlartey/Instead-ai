import re
from dataclasses import replace

from app.models.search_filter_updates import SearchFilterUpdates
from app.models.search_intent import SearchIntent
from app.schemas.search import SearchFilters
from app.schemas.search_intent import (
    apply_filters,
    firm_needs,
)
from app.services.need_checker import METERS_PER_MILE


WALKING_METERS_PER_MINUTE = 80
MAX_METERS = 50000
METERS_PER_UNIT = {
    "mi": METERS_PER_MILE,
    "km": 1000,
    "m": 1,
}
NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "half a": 0.5,
    "two": 2,
    "three": 3,
    "five": 5,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
}
NUMBER = rf"(\d+(?:\.\d+)?|{'|'.join(sorted(NUMBER_WORDS, key=len, reverse=True))})"

DISTANCE = re.compile(
    rf"\b(?:within|under|less than|no more than|up to) {NUMBER}[ -]?"
    r"(mi|km|m)(?:les?|lomet(?:er|re)s?|et(?:er|re)s?)?\b"
    r"(?: away| of (?:me|here))?",
    re.IGNORECASE,
)
WALK = re.compile(
    rf"(?:\b(?:within|under|less than) )?\b{NUMBER}[ -]?min(?:ute)?s?"
    r"(?:'s?)?[ -]walk\b(?: away)?",
    re.IGNORECASE,
)
OPEN_NOW = re.compile(
    r"\b(?:open (?:right )?now|currently open|open at the moment)\b",
    re.IGNORECASE,
)
CHEAP = re.compile(
    # "My budget is flexible" does not ask for a low price.
    r"\b(?:cheap|affordable|inexpensive|low[ -]cost|"
    r"budget[ -]friendly|on a (?:\w+ )?budget)\b"
)
NEGATION = re.compile(
    r"\b(?:not|no|never|don't|doesn't|isn't)(?: \w+){0,3} $"
)

RELATIVE_WORDS = {
    # "Closer to the station" is about another place.
    "max_distance_meters": re.compile(
        r"\b(?:closer|nearer)\b(?! to (?!me\b))"
    ),
    "price_levels": re.compile(r"\b(?:cheaper|less expensive)\b"),
}
# Words that let go of a need, such as "it can be any price".
LETTING_GO = re.compile(
    r"\b(?:any|even if|forget|ignore|no longer|not|regardless|"
    r"without)\b|n't\b"
)
FILLER = re.compile(
    r"\b(?:a|an|and|any|anything|are|bit|can|choices?|find|give|i|is|"
    r"it|little|me|much|need|ones?|options?|or|place|places|please|"
    r"show|some|somewhere|something|that's|there|to|want|what about|"
    r"you)\b|[^\w\s]"
)


def read_stated_needs(text: str) -> SearchFilters:
    """Read needs that are written plainly, without any AI."""

    text = _normalize(text)

    return SearchFilters(
        price_levels=(1,) if _find(CHEAP, text) else (),
        open_now=True if _find(OPEN_NOW, text) else None,
        max_distance_meters=_read_distance(text),
    )


def add_stated_needs(intent: SearchIntent) -> SearchIntent:
    """Add plainly written needs that the assistant left out."""

    known = firm_needs(intent)
    stated = read_stated_needs(intent.original_query)

    return apply_filters(
        intent,
        SearchFilters(
            price_levels=(
                () if known.price_levels else stated.price_levels
            ),
            open_now=None if known.open_now else stated.open_now,
            max_distance_meters=(
                None
                if known.max_distance_meters
                else stated.max_distance_meters
            ),
        ),
    )


def read_without_assistant(query: str) -> SearchIntent:
    """
    Read a request when the assistant cannot.

    Distance and opening hours are checked against each place, so they
    are left out of the words to search for.
    """

    search_query = query

    for pattern in (DISTANCE, WALK, OPEN_NOW):
        search_query = pattern.sub(" ", search_query)

    return SearchIntent(
        original_query=query,
        search_query=" ".join(search_query.split()) or query,
    )


def names_only_relative_needs(message: str) -> bool:
    """Say whether a follow-up is only "closer", "cheaper" or both."""

    text = _normalize(message)
    rest = text

    for pattern in RELATIVE_WORDS.values():
        rest = pattern.sub(" ", rest)

    return rest != text and not FILLER.sub(" ", rest).strip()


def tighten(
    message: str,
    updates: SearchFilterUpdates,
    intent: SearchIntent,
    places: list[dict],
) -> SearchFilterUpdates:
    """
    Make "closer" and "cheaper" stricter than the current limits.

    A distance written in the message is used as it is. Without any
    limit, the first place in the results is the one to improve on.
    The other needs stay unless the message lets go of them.
    """

    text = _normalize(message)
    needs = firm_needs(intent)
    first = places[0] if places else {}
    changes = {}

    if _find(RELATIVE_WORDS["max_distance_meters"], text):
        changes["max_distance_meters"] = _read_distance(
            text
        ) or _stricter(
            updates.max_distance_meters,
            _closer_limit(needs.max_distance_meters, first),
            needs.max_distance_meters,
        )

    if _find(RELATIVE_WORDS["price_levels"], text):
        changes["price_levels"] = _cheaper_levels(
            updates.price_levels,
            needs.price_levels,
            first.get("price_level"),
        )

    changes = {name: value for name, value in changes.items() if value}

    if not changes:
        return updates

    return replace(
        updates,
        **changes,
        removed=tuple(
            name
            for name in updates.removed
            if name not in changes and LETTING_GO.search(text)
        ),
    )


def _stricter(
    suggested: int | None,
    computed: int | None,
    current: int | None,
) -> int | None:
    if suggested and suggested < (current or computed or 0):
        return suggested

    return computed


def _closer_limit(current: int | None, first: dict) -> int | None:
    if current:
        return max(1, current // 2)

    miles = first.get("distance_miles")

    if isinstance(miles, bool) or not isinstance(miles, (int, float)):
        return None

    return min(MAX_METERS, max(1, int(miles * METERS_PER_MILE) - 1))


def _cheaper_levels(
    suggested: tuple[int, ...] | None,
    current: tuple[int, ...],
    first_price: int | None,
) -> tuple[int, ...]:
    highest = max(current) if current else first_price or 2

    if suggested and max(suggested) < highest:
        return suggested

    # Nothing is cheaper than the lowest level, so it stays.
    return tuple(range(1, highest)) or (1,)


def _read_distance(text: str) -> int | None:
    if match := _find(DISTANCE, text):
        meters = _number(match[1]) * METERS_PER_UNIT[match[2]]
    elif match := _find(WALK, text):
        meters = _number(match[1]) * WALKING_METERS_PER_MINUTE
    else:
        return None

    return round(meters) if 1 <= meters <= MAX_METERS else None


def _find(pattern: re.Pattern, text: str) -> re.Match | None:
    """Find a phrase that is not turned around by a word like "not"."""

    match = pattern.search(text)

    if match and NEGATION.search(text[: match.start()]):
        return None

    return match


def _number(text: str) -> float:
    return NUMBER_WORDS.get(text) or float(text)


def _normalize(text: str) -> str:
    return " ".join(text.lower().replace("’", "'").split())
