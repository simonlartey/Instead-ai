"""Reads when a place should be open, without any AI."""

import re

from app.models.stated_time import DAY_MINUTES, TOMORROW, StatedTime


WEEKDAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)
# In hours. The night goes on after midnight.
DAY_PARTS = {
    "morning": (6, 12),
    "afternoon": (12, 17),
    "evening": (17, 22),
    "night": (20, 26),
}
# "Past midnight" asks for a place that is open in the hours after it,
# not for one that opens at 5 AM.
AFTER_MINUTES = 3 * 60
BEFORE_MINUTES = 2 * 60
LATE_START = 23 * 60
NIGHT_ENDS = 5 * 60

_DAY = rf"(?:on |this |next )?(?:{'|'.join(WEEKDAYS)})|tomorrow|tonight|today"
_CLOCK = r"\d{1,2}(?::[0-5]\d)? ?(?:am|pm|a\.m\.?|p\.m\.?)(?!\w)"
_WORD_CLOCK = r"(?:midnight|noon|midday)\b"
# A number alone is a time only before a word that can follow one.
_BARE = (
    r"\d{1,2}(?::[0-5]\d)?(?=$|[,;!?]|\.(?: |$)| (?:and|at night|for|in|"
    r"near|on|or|please|that|tomorrow|tonight|with)\b)"
)
_AFTER = r"past|after|later than"
_UNTIL = r"until|till|til"
_LINK = (
    rf"(?P<link>{_AFTER}|{_UNTIL}|before|at|around|about|by|from)"
    r" (?:at least |about |around )?"
)
CLOCK_TIME = re.compile(
    # "My 9 am class" is not about opening hours.
    r"(?<!\bmy )(?<!\ba )(?<!\ban )(?<!\bthe )\b"
    rf"(?:{_LINK}(?P<linked>{_WORD_CLOCK}|{_CLOCK}|{_BARE})"
    rf"|(?P<alone>{_WORD_CLOCK}|{_CLOCK}))",
    re.IGNORECASE,
)
SPAN = re.compile(
    r"\b(?:from |between )?(?P<first>\d{1,2}(?::[0-5]\d)?(?: ?[ap]m)?)"
    r"(?: ?[-–] ?| to | and | until )"
    r"(?P<last>\d{1,2}(?::[0-5]\d)? ?[ap]m|midnight|noon)\b",
    re.IGNORECASE,
)
ALL_DAY = re.compile(
    r"\b(?:24[ -]?hours?|24h|24/7|around the clock)(?!\w)", re.IGNORECASE
)
ALL_NIGHT = re.compile(r"\b(?:open )?all night\b", re.IGNORECASE)
LATE = re.compile(
    r"\b(?:late (?:at )?night|late tonight|open late)\b", re.IGNORECASE
)
DAY = re.compile(rf"\b(?P<day>{_DAY})\b", re.IGNORECASE)
DAY_PART = re.compile(
    rf"\b(?P<day>{_DAY}|this) (?:in the )?"
    rf"(?P<part>{'|'.join(DAY_PARTS)})\b",
    re.IGNORECASE,
)
# A weekday alone can be part of a name.
WHOLE_DAY = re.compile(
    rf"\b(?P<day>today|tonight|tomorrow|"
    rf"(?:(?:on|this|next|open) )(?:{'|'.join(WEEKDAYS)}))\b(?!')",
    re.IGNORECASE,
)
ANY_TIME = re.compile(
    r"\bany ?time\b|\bany hours?\b|\bwhenever\b|"
    r"\b(?:does not|doesn't|don't|no) (?:have to|need to) be open\b|"
    r"\b(?:hours|time) (?:does not|doesn't|don't) matter\b",
    re.IGNORECASE,
)
_TURNED_DOWN = re.compile(
    r"\b(?:not|no|never|don't|doesn't|isn't)(?: \w+){0,3} $", re.IGNORECASE
)
_LATE_CUE = re.compile(r"\b(?:tonight|night|evening|late)\b", re.IGNORECASE)


def split_time(text: str) -> tuple[StatedTime | None, str]:
    """Return the time in a request, and the words without it."""

    text = " ".join(text.replace("’", "'").split())

    for pattern, read in (
        (ALL_DAY, _read_all_day),
        (SPAN, _read_span),
        (CLOCK_TIME, _read_clock),
        (ALL_NIGHT, _read_all_night),
        (LATE, _read_late),
        (DAY_PART, _read_day_part),
        (WHOLE_DAY, _read_whole_day),
    ):
        for match in pattern.finditer(text):
            if _TURNED_DOWN.search(text[: match.start()]):
                continue

            time = read(match, text)

            if time is not None:
                rest = text[: match.start()] + " " + text[match.end() :]

                # Only the time is left to remove, such as "tonight".
                for other in (LATE, DAY_PART, DAY):
                    rest = other.sub(" ", rest)

                return time, " ".join(rest.split())

    return None, text


def read_time(text: str) -> StatedTime | None:
    return split_time(text)[0]


def write_clock(minutes: int) -> str:
    """Write 1500 as "1 AM"."""

    hour, minute = divmod(minutes % DAY_MINUTES, 60)

    if minute == 0 and hour in (0, 12):
        return "noon" if hour else "midnight"

    shown = f"{hour % 12 or 12}{f':{minute:02}' if minute else ''}"

    return f"{shown} {'AM' if hour < 12 else 'PM'}"


def _read_all_day(match: re.Match[str], text: str) -> StatedTime:
    return StatedTime("24 hours", 0, DAY_MINUTES, is_all=True, from_now=True)


def _read_all_night(match: re.Match[str], text: str) -> StatedTime:
    return _on_day(text, "all night", 0, NIGHT_ENDS, True, is_all=True)


def _read_late(match: re.Match[str], text: str) -> StatedTime:
    return _on_day(
        text, "late at night", LATE_START, LATE_START + AFTER_MINUTES
    )


def _read_span(match: re.Match[str], text: str) -> StatedTime | None:
    last = _minutes(match["last"])
    # "2 to 4 PM" starts in the same half of the day.
    has_half = match["first"][-1].lower() == "m"

    if not has_half and match["last"][0].isalpha():
        return None

    first = _minutes(
        match["first"] + ("" if has_half else match["last"][-2:])
    )

    if first is None or last is None:
        return None

    if first >= last:
        if has_half:
            last += DAY_MINUTES
        else:
            first -= DAY_MINUTES // 2

    return _on_day(
        text,
        f"from {write_clock(first)} to {write_clock(last)}",
        first,
        last,
        is_all=True,
    )


def _read_clock(match: re.Match[str], text: str) -> StatedTime | None:
    clock = match["linked"] or match["alone"]
    link = (match["link"] or "at").lower()
    is_bare = re.fullmatch(r"[\d:]+", clock) is not None
    is_late = None

    if is_bare:
        if _LATE_CUE.search(text):
            is_late = True
        elif re.search(r"\bmorning\b", text, re.IGNORECASE):
            is_late = False
        elif re.fullmatch(f"{_AFTER}|{_UNTIL}", link) and (
            5 <= int(clock.split(":")[0]) <= 11
        ):
            # Few places are open until 10 AM.
            is_late = True
        else:
            return None

    minutes = _minutes(clock, is_late)

    if minutes is None:
        return None

    shown = write_clock(minutes)
    # The night of a day goes on after midnight.
    is_night = minutes == 0 or (
        minutes < NIGHT_ENDS
        and (link != "at" or _LATE_CUE.search(text) is not None)
    )

    if re.fullmatch(_AFTER, link):
        words = f"{'past' if minutes == 0 else 'after'} {shown}"
        start, end = minutes, minutes + AFTER_MINUTES
    elif re.fullmatch(_UNTIL, link):
        words, start, end = f"until {shown}", minutes - 1, minutes
    elif link == "before":
        words = f"before {shown}"
        start, end = minutes - BEFORE_MINUTES, minutes
    else:
        words, start, end = f"at {shown}", minutes, minutes + 1

    return _on_day(text, words, start, end, is_night)


def _read_day_part(match: re.Match[str], text: str) -> StatedTime:
    part = match["part"].lower()
    first, last = DAY_PARTS[part]
    day = _read_day(match["day"])

    if day is None:
        words = f"this {part}"
    elif day == TOMORROW:
        words = f"tomorrow {part}"
    else:
        words = f"{_name_day(day)} {part}"

    return StatedTime(words, first * 60, last * 60, day)


def _read_whole_day(match: re.Match[str], text: str) -> StatedTime:
    day = _read_day(match["day"])

    if match["day"].lower() == "tonight":
        return StatedTime("tonight", 18 * 60, 26 * 60)

    return StatedTime(
        "today" if day is None else _name_day(day), 0, DAY_MINUTES, day
    )


def _on_day(
    text: str,
    words: str,
    start: int,
    end: int,
    is_night: bool = False,
    is_all: bool = False,
) -> StatedTime:
    """Add the day that the text names. Without one, it is the next time."""

    match = DAY.search(text)
    day = _read_day(match["day"]) if match else None

    if day is None:
        if match and match["day"].lower() == "tonight":
            words = f"{words} tonight"
    else:
        words = f"{_name_day(day)} {words}"

        if is_night:
            start, end = start + DAY_MINUTES, end + DAY_MINUTES

    return StatedTime(words, start, end, day, is_all)


def _read_day(text: str) -> str | int | None:
    name = text.lower().split()[-1]

    if name == TOMORROW:
        return TOMORROW

    return next(
        (
            number
            for number, weekday in enumerate(WEEKDAYS)
            if weekday.lower() == name
        ),
        None,
    )


def _name_day(day: str | int) -> str:
    return f"on {WEEKDAYS[day]}" if isinstance(day, int) else day


def _minutes(clock: str, is_late: bool | None = None) -> int | None:
    """Return the minutes since midnight. "10" alone needs a half."""

    clock = clock.lower().replace(".", "").replace(" ", "")

    if clock == "midnight":
        return 0

    if clock in ("noon", "midday"):
        return 12 * 60

    match = re.fullmatch(r"(\d+)(?::(\d+))?(am|pm)?", clock)

    if match is None or not 1 <= int(match[1]) <= 12:
        return None

    hour = int(match[1]) % 12

    if match[3]:
        is_late = match[3] == "pm"
    elif is_late and hour < 5:
        # "Until 2" at night is after midnight.
        is_late = False

    return (hour + 12 * bool(is_late)) * 60 + int(match[2] or 0)
