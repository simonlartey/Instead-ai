"""Chance that comes out the same on every computer."""

import hashlib
import random


def digest(*parts: object) -> str:
    """Return 64 characters that depend only on these values."""

    text = ":".join(str(part) for part in parts)

    return hashlib.sha256(text.encode()).hexdigest()


def make_chance(*parts: object) -> random.Random:
    """
    Return a source of chance for one purpose.

    Each purpose has its own, so that a change in one place does not
    move everything else.
    """

    return random.Random(int(digest("chance", *parts), 16))
