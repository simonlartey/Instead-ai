import re
from dataclasses import replace

from app.models.search_filter_updates import (
    MAX_PLACE_LENGTH,
    SearchFilterUpdates,
)
from app.models.search_intent import SearchIntent
from app.models.soft_needs import SOFT_NEED_PHRASE, find_soft_need
from app.models.stated_time import StatedTime
from app.schemas.search import SearchFilters
from app.schemas.search_intent import (
    apply_filters,
    firm_needs,
)
from app.services.need_checker import METERS_PER_MILE
from app.services.time_reader import ANY_TIME, read_time, split_time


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
_WORDS = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
NUMBER = rf"(\d+(?:\.\d+)?|{_WORDS})"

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

# Where the name of a place stops. "St." and "Mt." are part of a name.
NAME_END = (
    r"(?=$|[,;!?]|(?<!\bst)(?<!\bmt)\.(?: |$)| "
    r"(?:also|and|because|but|for|if|instead|less|now|open|please|"
    r"right now|since|so|that|today|tomorrow|tonight|too|under|when|"
    r"where|which|while|with|within|after|before|past|until|till|"
    r"late (?:at )?night|at (?:\d+|midnight|noon)|\d{1,2} ?[ap]m)\b)"
)
# "Near me" and "near a park" do not name a place, and neither does
# "near the water". The assistant can still read those.
NAMED_PLACE = re.compile(
    r"\b(?:close to|closer to|nearer to|near to|near|next to|"
    r"not far from) "
    r"(?!(?:me|here|us|you|my|our|your|his|her|their|a|an|any|some|"
    r"each|both|these|those|home|work|there|it|them|this|that|where|"
    r"campus|downtown|public|being|free|closing|one of)\b)"
    rf"(?!the \w+{NAME_END})"
    r"(?!the (?:first|second|third|last|other)\b)"
    rf"(\w[^,;!?]*?){NAME_END}",
    re.IGNORECASE,
)
NEAR_USER = re.compile(
    r"\b(?:close to|closer to|nearer to|near to|near|next to|around) "
    r"(?:me|us|here|where i am|my (?:current )?location)\b",
    re.IGNORECASE,
)
QUESTION = re.compile(r"(?:is|are|was|were|does|do)\b", re.IGNORECASE)
ASKS = re.compile(
    r"(?:which|what(?! about)|how(?! about)|who|when|where|why)\b",
    re.IGNORECASE,
)
# Words that show that the user did set a limit of some kind.
LIMITS_DISTANCE = re.compile(
    # The "m" in "I'm" is not a unit.
    r"(?<!')\b(?:walk\w*|on foot|miles?|mi|k?m|kilomet(?:er|re)s?|"
    r"met(?:er|re)s?|feet|ft|yards?|min(?:ute)?s?|half an hour|"
    r"blocks?|driv\w+)\b"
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
    r"\b(?:a|actually|an|and|any|anything|are|bit|can|choices?|find|"
    r"give|i|instead|is|it|little|me|much|need|ones?|options?|or|"
    r"place|places|please|show|some|somewhere|something|that's|"
    r"there|to|want|what about|you)\b|[^\w\s]"
)

# Words around a wish, such as "it should also have good wifi".
WISH_FILLER = re.compile(
    r"\b(?:also|fast|good|has|have|having|must|open|plus|should|strong|"
    r"that|which|with)\b"
)


def read_soft_needs(text: str) -> tuple[str, ...]:
    """Read needs such as "wifi" that are named and not turned down."""

    text = _normalize(text)
    needs = {
        find_soft_need(match[0]): None
        for match in SOFT_NEED_PHRASE.finditer(text)
        if not NEGATION.search(text[: match.start()])
    }

    return tuple(need for need in needs if need)


def is_question(message: str) -> bool:
    """Say whether a follow-up asks about the places on screen."""

    return bool(QUESTION.match(message) or ASKS.match(message))


def read_plain_wishes(message: str) -> SearchFilterUpdates | None:
    """
    Read a follow-up that only adds known needs, such as "with wifi".

    Return nothing for a question, or with any word that is not known,
    such as "not" or another kind of place.
    """

    text = _normalize(message)

    if QUESTION.match(text) or "?" in text:
        return None

    open_at, rest = split_time(text)

    for pattern in (
        DISTANCE, WALK, OPEN_NOW, CHEAP, SOFT_NEED_PHRASE, WISH_FILLER,
        FILLER,
    ):
        rest = pattern.sub(" ", rest)

    if rest.strip():
        return None

    stated = read_stated_needs(text)
    updates = SearchFilterUpdates(
        price_levels=stated.price_levels or None,
        open_now=stated.open_now,
        max_distance_meters=stated.max_distance_meters,
        open_at=open_at,
        soft_needs=read_soft_needs(split_time(text)[1]),
    )

    return updates if updates.has_updates() else None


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


def add_stated_time(intent: SearchIntent) -> SearchIntent:
    """
    Read a time other than now from the words of a request.

    It replaces "open now", also when the assistant chose that, unless
    the request says both.
    """

    text = intent.original_query
    open_at = read_open_time(text)

    if open_at is None:
        return intent

    return replace(
        intent,
        open_at=open_at,
        open_now=True if says_now(text) else None,
        # Other names for the same wish.
        soft_needs=tuple(
            need for need in intent.soft_needs if need != "late_night"
        ),
        preferences=tuple(
            text for text in intent.preferences if read_time(text) is None
        ),
    )


def read_open_time(text: str) -> StatedTime | None:
    """Read a time that is not in a name, such as "24 Hour Fitness"."""

    return read_time(NAMED_PLACE.sub(" ", " ".join(text.split())))


def says_now(text: str) -> bool:
    return _find(OPEN_NOW, _normalize(text)) is not None


def add_time(
    message: str, updates: SearchFilterUpdates
) -> SearchFilterUpdates:
    """Use the time in a follow-up instead of "open now"."""

    open_at = read_open_time(message)

    if open_at is None:
        return updates

    return replace(
        updates,
        open_at=open_at,
        open_now=True if says_now(message) else None,
        removed=tuple(n for n in updates.removed if n != "open_now"),
    )


def keep_filters(message: str, filters: SearchFilters) -> SearchFilters:
    """Drop an earlier "open now" when a follow-up names a time."""

    if ANY_TIME.search(message) or (
        read_open_time(message) is not None and not says_now(message)
    ):
        return replace(filters, open_now=None)

    return filters


def read_named_place(text: str) -> str | None:
    """Read the place in a phrase such as "close to Logan Airport"."""

    match = _find(NAMED_PLACE, " ".join(text.split()))

    return match[1].strip()[:MAX_PLACE_LENGTH] if match else None


def drop_unstated_limit(intent: SearchIntent) -> SearchIntent:
    """Forget a distance limit that the assistant made up."""

    if intent.max_distance_meters is None or LIMITS_DISTANCE.search(
        _normalize(intent.original_query)
    ):
        return intent

    return replace(intent, max_distance_meters=None)


def names_only_a_move(message: str) -> bool:
    """Say whether a follow-up only moves the search somewhere else."""

    if QUESTION.match(message) or not (
        read_named_place(message) or asks_near_user(message)
    ):
        return False

    rest = " ".join(message.split())

    for pattern in (NAMED_PLACE, NEAR_USER):
        rest = pattern.sub(" ", rest)

    return not FILLER.sub(" ", rest.lower()).strip()


def asks_near_user(message: str) -> bool:
    return _find(NEAR_USER, " ".join(message.split())) is not None


def leaves_named_place(message: str, intent: SearchIntent) -> bool:
    """Say whether a follow-up goes back to the chosen location."""

    return bool(
        intent.near_place
        and asks_near_user(message)
        and not read_named_place(message)
    )


def move_search(
    message: str,
    updates: SearchFilterUpdates,
    intent: SearchIntent,
) -> SearchFilterUpdates:
    """
    Search around the place that a follow-up names, or the user.

    "Close to Logan Airport" sets no limit in miles, so a limit that
    the assistant chose is left out.
    """

    near_place = updates.near_place or read_named_place(message)
    is_leaving = leaves_named_place(message, intent)

    if near_place is None and not is_leaving:
        return updates

    removed = set(updates.removed) - {"near_place"}

    if is_leaving:
        near_place = None
        removed.add("near_place")

    return replace(
        updates,
        near_place=near_place,
        max_distance_meters=(
            updates.max_distance_meters
            if LIMITS_DISTANCE.search(_normalize(message))
            else None
        ),
        removed=tuple(sorted(removed)),
    )


def continue_from(
    previous: SearchIntent,
    message: str,
    intent: SearchIntent,
) -> SearchIntent:
    """
    Carry the named place into a new search in the same conversation.

    The assistant wrote the new request, so a distance limit counts
    only if the user stated one, now or before.
    """

    text = _normalize(message)
    intent = _continue_time(previous, message, intent)

    if (
        firm_needs(previous).max_distance_meters is None
        and not LIMITS_DISTANCE.search(text)
        and not _find(RELATIVE_WORDS["max_distance_meters"], text)
    ):
        intent = replace(intent, max_distance_meters=None)

    if leaves_named_place(message, previous):
        return replace(intent, near_place=None, near_point=None)

    near_place = (
        read_named_place(message)
        or intent.near_place
        or previous.near_place
    )
    is_same_place = (
        near_place is not None
        and near_place.lower() == (previous.near_place or "").lower()
    )

    return replace(
        intent,
        near_place=near_place,
        near_point=previous.near_point if is_same_place else None,
    )


def _continue_time(
    previous: SearchIntent,
    message: str,
    intent: SearchIntent,
) -> SearchIntent:
    """Keep the time of the conversation until a message replaces it."""

    if ANY_TIME.search(message):
        return replace(intent, open_at=None, open_now=None)

    if open_at := read_open_time(message):
        return replace(
            intent,
            open_at=open_at,
            open_now=True if says_now(message) else None,
        )

    if says_now(message):
        return replace(intent, open_at=None, open_now=True)

    if previous.open_at is None:
        return intent

    return replace(
        intent, open_at=previous.open_at, open_now=previous.open_now
    )


def read_without_assistant(query: str) -> SearchIntent:
    """
    Read a request when the assistant cannot.

    Distance, opening hours and a named place are handled apart from
    the words to search for, so they are left out of them.
    """

    search_query = split_time(query)[1]

    near_place = read_named_place(query)
    patterns = [DISTANCE, WALK, OPEN_NOW]

    if near_place:
        patterns.append(NAMED_PLACE)

    for pattern in patterns:
        search_query = pattern.sub(" ", search_query)

    return SearchIntent(
        original_query=query,
        search_query=" ".join(search_query.split()) or query,
        soft_needs=read_soft_needs(search_query),
        near_place=near_place,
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
