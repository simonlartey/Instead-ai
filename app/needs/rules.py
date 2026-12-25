"""Reads a sentence with word lists and patterns, without any model."""

import re
from collections import defaultdict
from collections.abc import Iterable
from datetime import time

from app.demand.choices import WINDOW_HOURS, Category, Need, TimeWindow
from app.needs.reading import Asks, Days, Found, Reading, T
from app.needs.words import CATEGORIES, COMMON, NEEDS, TELLING
from app.services.request_reader import NUMBER_WORDS


_NUMBERS: dict[str, float] = {
    **NUMBER_WORDS,
    "four": 4,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "eleven": 11,
    "twelve": 12,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}


def _any_of(words: Iterable[str]) -> str:
    """Match the longest one first, also with an "s" at the end."""

    longest = sorted(set(words), key=lambda word: (-len(word), word))

    return rf"\b(?:{'|'.join(map(re.escape, longest))})(?:s|es)?\b"


_TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
_ONES = "one|two|three|four|five|six|seven|eight|nine"
_NUMBER = (
    rf"\d+(?:\.\d+)?|(?:{_TENS})[ -](?:{_ONES})|"
    + "|".join(sorted(_NUMBERS, key=len, reverse=True))
)
_MONEY = re.compile(
    rf"\$ ?(\d+(?:\.\d+)?)|\b({_NUMBER}) (?:dollars?|bucks?)\b"
)
# "More than $20" is not the highest price.
_LOWEST = re.compile(r"(?<!no )(?<!not )\b(?:more than|at least|over) $")

_CLOCK = re.compile(
    r"\b(?:(before|by) )?(\d{1,2})(?::(\d\d))? ?(am|pm)\b"
)
_TIMES = (
    (
        TimeWindow.LATE_NIGHT,
        re.compile(r"\b(?:midnight|late (?:at )?night)\b"),
    ),
    (TimeWindow.EVENING, re.compile(r"\b(?:evening|tonight)\b")),
    (TimeWindow.AFTERNOON, re.compile(r"\b(?:afternoon|after lunch)\b")),
    (TimeWindow.MORNING, re.compile(r"\bmorning\b")),
)
_DAYS = (
    (Days.WEEKEND, re.compile(r"\b(?:weekend|saturday|sunday)s?\b")),
    (
        Days.TODAY,
        re.compile(
            r"\b(?:today|tonight|this (?:morning|afternoon|evening)|"
            r"same day|before tomorrow)\b"
        ),
    ),
)

# What follows "not", up to the next word that starts something else.
_EXCLUDED = re.compile(
    r"\b(?:not|no|nothing|never|without|except|avoid(?:s|ing)?|"
    r"rather than|instead of|(?:do|does|is|are)n't)\b"
    r"((?: (?!(?:and|at|before|but|for|in|on|or|please|so|to|under|with)\b)"
    r"[\w'-]+){1,5})"
)
_NOT_EXCLUDED = re.compile(
    # "No car" says how someone travels, and "not over $5" is a price.
    r"^(?:more|later|less|longer|noise|sure|over|help|(?:a |my )?car)\b"
)
_BEFORE_IT = re.compile(
    r"^(?:(?:a|an|any|be|by|drink|eat|everything is|like|need|take|the|"
    r"that|too|very|want) )+(?=\w)"
)
_AFTER_IT = re.compile(r" (?:in it|it|ones?|please)$")

_CATEGORY = {
    category: re.compile(_any_of(words))
    for category, words in CATEGORIES.items()
}
_NEED = {need: re.compile(_any_of(words)) for need, words in NEEDS.items()}
_GROUP = re.compile(
    rf"\bfor (?:a group|a team|({_NUMBER})"
    r"(?! ?(?:dollar|buck|am|pm|minute|hour|day|week|month)))\b"
)
_PEOPLE = re.compile(rf"\b({_NUMBER}) (?:of us|people|friends|guests)\b")
SMALLEST_GROUP = 4
_BROUGHT = re.compile(
    r"\b(?:bring|brought|dropped off|send|sent)\b.{0,40}? (?:at|to) "
    r"(?:my|our) (?:apartment|door|dorm|flat|home|house|place|room)\b"
    r"|\bbrought to campus\b"
)
_FOR_STUDENTS = re.compile(
    r"\b(?:cheaper|deals?|discounts?|money off|offers?|prices?|rates?)"
    r" for students\b"
)
_TELLING = re.compile(_any_of(TELLING))

_KNOWN_WORDS = {
    word
    for words in (*CATEGORIES.values(), *NEEDS.values())
    for phrase in words
    for word in phrase.split()
    if len(word) > 4
} | {
    "afternoon",
    "dollars",
    "evening",
    "midnight",
    "morning",
    "tonight",
    "weekend",
}


def read_by_rules(text: str) -> Reading:
    """Return what a sentence says plainly."""

    return Reading(Asks.NOTHING) if only_tells(text) else read_details(text)


def only_tells(text: str) -> bool:
    """Say whether a sentence tells something and asks for nothing."""

    text = _normalize(text)

    for found in _read_excluded(text):
        text = text.replace(found.source, " ")

    return _TELLING.search(text) is not None


def read_details(text: str) -> Reading:
    text = _normalize(text)
    excluded = _read_excluded(text)
    # A word after "not" says nothing about what someone wants.
    wanted = text

    for found in excluded:
        wanted = wanted.replace(found.source, " ")

    category = _read_category(wanted)

    return Reading(
        asks=Asks.NOT_SURE if category is None else Asks.SOMETHING,
        category=category,
        max_price_cents=_read_price(text),
        time_window=_read_time(text),
        days=_first(_DAYS, text),
        needs=_read_needs(text, wanted),
        excluded=excluded,
    )


def list_wanted_words(text: str) -> set[str]:
    """Return the words about the thing, without price, time and "not"."""

    text = _normalize(text)
    found = (
        _read_price(text),
        _read_time(text),
        _first(_DAYS, text),
        *_read_excluded(text),
    )

    for item in found:
        if item is not None:
            text = text.replace(item.source, " ")

    return {
        word for word in re.findall(r"[a-z]{3,}", text) if word not in COMMON
    }


def _normalize(text: str) -> str:
    """Also put swapped letters back, if that makes one known word."""

    text = " ".join(text.lower().replace("’", "'").split())

    return re.sub(r"[a-z]{5,}", lambda match: _correct_word(match[0]), text)


def _correct_word(word: str) -> str:
    return _BY_LETTERS.get(_letters(word), word)


def _letters(word: str) -> tuple[str, str, str]:
    return word[0], "".join(sorted(word[1:-1])), word[-1]


_BY_LETTERS = {
    _letters(form): form
    for word in sorted(_KNOWN_WORDS)
    for form in (word, f"{word}s")
}


def _read_excluded(text: str) -> tuple[Found[str], ...]:
    found = []

    for match in _EXCLUDED.finditer(text):
        words = match[1].strip()

        if _NOT_EXCLUDED.match(words):
            continue

        value = _AFTER_IT.sub("", _BEFORE_IT.sub("", words))
        found.append(Found(value, match[0], 0.8))

    return tuple(found)


def _read_category(text: str) -> Found[Category] | None:
    """Count the words of each category. A longer phrase counts more."""

    words: dict[Category, list[re.Match[str]]] = defaultdict(list)

    for category, pattern in _CATEGORY.items():
        words[category] = list(pattern.finditer(text))

    points = {
        category: sum(len(match[0].split()) for match in matches)
        for category, matches in words.items()
        if matches
    }

    if not points:
        return None

    # With equal points, the one that is named first.
    best = min(
        points,
        key=lambda category: (-points[category], words[category][0].start()),
    )

    return Found(
        best,
        ", ".join(match[0] for match in words[best]),
        points[best] / sum(points.values()),
    )


def _read_price(text: str) -> Found[int] | None:
    for match in _MONEY.finditer(text):
        if not _LOWEST.search(text[: match.start()]):
            return Found(round(_number(match[1] or match[2]) * 100), match[0])

    return None


def _read_time(text: str) -> Found[TimeWindow] | None:
    if match := _CLOCK.search(text):
        hour, minute = int(match[2]), int(match[3] or 0)

        if 1 <= hour <= 12 and minute < 60:
            minutes = (hour % 12 + 12 * (match[4] == "pm")) * 60 + minute

            # Before noon is still the morning.
            if match[1]:
                minutes = (minutes - 1) % (24 * 60)

            return Found(_window_at(time(*divmod(minutes, 60))), match[0])

    return _first(_TIMES, text)


def _window_at(moment: time) -> TimeWindow:
    return next(
        (
            window
            for window, (start, end) in WINDOW_HOURS.items()
            if start <= moment < end
        ),
        TimeWindow.LATE_NIGHT,
    )


def _read_needs(text: str, wanted: str) -> tuple[Found[Need], ...]:
    found = {}

    for need, pattern in _NEED.items():
        # "No meat" is a need and also something to leave out.
        match = pattern.search(wanted) or next(
            (
                match
                for match in pattern.finditer(text)
                if match[0].startswith(("no ", "without "))
            ),
            None,
        )

        if match:
            found[need] = Found(need, match[0], 0.9)

    for need, pattern in (
        (Need.DELIVERY, _BROUGHT),
        (Need.STUDENT_DISCOUNT, _FOR_STUDENTS),
    ):
        if match := pattern.search(wanted):
            found.setdefault(need, Found(need, match[0], 0.7))

    match = _GROUP.search(text) or _PEOPLE.search(text)

    if match and (not match[1] or _number(match[1]) >= SMALLEST_GROUP):
        found.setdefault(
            Need.GROUP_FRIENDLY, Found(Need.GROUP_FRIENDLY, match[0], 0.7)
        )

    return tuple(found[need] for need in sorted(found))


def _first(
    patterns: Iterable[tuple[T, re.Pattern[str]]], text: str
) -> Found[T] | None:
    for value, pattern in patterns:
        if match := pattern.search(text):
            return Found(value, match[0])

    return None


def _number(text: str) -> float:
    parts = text.replace("-", " ").split(" ")

    if len(parts) == 2 and parts[0] in _TENS.split("|"):
        return _NUMBERS[parts[0]] + _NUMBERS[parts[1]]

    return _NUMBERS.get(text) or float(text)
