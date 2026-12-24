from dataclasses import dataclass, field

from app.models.stated_time import StatedTime


@dataclass(frozen=True)
class NearbyPoint:
    """The place that distances are measured from."""

    latitude: float
    longitude: float
    address: str | None = None


@dataclass(frozen=True)
class SearchIntent:
    original_query: str
    search_query: str
    category: str | None = None
    cuisine: str | None = None
    price_levels: tuple[str, ...] = field(default_factory=tuple)
    preferences: tuple[str, ...] = field(default_factory=tuple)
    max_distance_meters: int | None = None
    open_now: bool | None = None
    minimum_rating: float | None = None
    soft_needs: tuple[str, ...] = field(default_factory=tuple)
    # A place that the user names, such as "Logan Airport". The point is
    # looked up once and kept for follow-ups.
    near_place: str | None = None
    near_point: NearbyPoint | None = None
    # A time other than now, such as "past midnight".
    open_at: StatedTime | None = None
