import re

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
    r"\b(?:cheap|affordable|inexpensive|budget|low[ -]cost)\b"
)
NEGATION = re.compile(
    r"\b(?:not|no|never|don't|doesn't|isn't)(?: \w+){0,3} $"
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
