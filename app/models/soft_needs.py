import re


# Needs that make a place better but do not rule others out. Each is
# listed with other ways to write it.
SOFT_NEEDS = {
    "quiet": ("calm", "peaceful", "silent"),
    "outlets": (
        "charging",
        "electrical outlets",
        "outlet",
        "plugs",
        "power outlets",
    ),
    "wifi": ("free wifi", "internet", "wi fi"),
    "study_friendly": (
        "good for studying",
        "laptop friendly",
        "study",
        "studying",
    ),
    "group_friendly": (
        "good for groups",
        "group",
        "group seating",
        "group tables",
        "groups",
        "large group",
        "large groups",
    ),
    "outdoor": ("outdoor seating", "outdoors", "outside", "patio"),
    "late_night": ("late", "open late"),
    "live_music": (),
    "reservations": ("reservable", "takes reservations"),
    "student_discount": (
        "student discounts",
        "student price",
        "student pricing",
    ),
    "vegetarian": ("vegetarian options",),
    "vegan": ("vegan options",),
    "halal": (),
    "kosher": (),
    "gluten_free": ("gluten free options",),
}


def _normalize(text: str) -> str:
    """Write a phrase one way, also when it is plural."""

    return " ".join(re.split(r"[\s_-]+", text.lower())).strip().rstrip("s")


_NEEDS_BY_PHRASE = {
    _normalize(phrase): need
    for need, phrases in SOFT_NEEDS.items()
    for phrase in (need, *phrases)
}


# Longer phrases first, so that "wifi" does not cut "free wifi" in two.
SOFT_NEED_PHRASE = re.compile(
    r"\b(?:"
    + "|".join(
        re.escape(phrase).replace(r"\ ", "[ -]")
        for phrase in sorted(_NEEDS_BY_PHRASE, key=len, reverse=True)
    )
    + r")s?\b",
    re.IGNORECASE,
)


def find_soft_need(text: str) -> str | None:
    """
    Return the need that a whole phrase names, if any.

    "Not quiet" names no need, because only whole phrases count.
    """

    return _NEEDS_BY_PHRASE.get(_normalize(text))
