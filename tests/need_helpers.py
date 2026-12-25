from math import cos, radians, sin

from app.needs.vector_type import LENGTH


def point(degrees):
    """Return a vector of length 1 that is turned by this angle."""

    angle = radians(degrees)

    return [cos(angle), sin(angle), *[0.0] * (LENGTH - 2)]
