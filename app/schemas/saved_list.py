from typing import Any


MAX_SAVED_LISTS = 20
MAX_NAME_LENGTH = 40

# Invisible, but some emoji and languages need them to join characters.
JOINERS = dict.fromkeys(map(ord, "\u200c\u200d"))


class SavedListValidationError(ValueError):
    """Raised when the data of a list is invalid."""


def parse_list_name(data: Any) -> str:
    """Return the name in a request, without extra spaces."""

    name = data.get("name") if isinstance(data, dict) else None
    name = " ".join(name.split()) if isinstance(name, str) else ""

    visible = name.translate(JOINERS)

    if (
        not visible
        or len(name) > MAX_NAME_LENGTH
        or not visible.isprintable()
    ):
        raise SavedListValidationError(
            f"Give the list a name of 1 to {MAX_NAME_LENGTH} characters."
        )

    return name
