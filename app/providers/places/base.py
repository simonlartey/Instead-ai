from abc import ABC, abstractmethod
from typing import Any


LIVE_DETAILS = (
    "id",
    "rating",
    "review_count",
    "price_level",
    "open_now",
    "phone",
    "website",
    "maps_url",
)


class PlacesProvider(ABC):
    """Interface for place-data providers."""

    @abstractmethod
    def search(
        self,
        query: str,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_meters: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return normalized places matching a search request."""
        raise NotImplementedError

    @abstractmethod
    def find_point(
        self,
        name: str,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any] | None:
        """Return where a named place is, or None if it is not found.

        The coordinates help to choose between places with one name.
        """
        raise NotImplementedError

    @abstractmethod
    def get_place(self, place_id: str) -> dict[str, Any]:
        """Return basic details of one place.

        Raises PlacesProviderError if the place cannot be loaded.
        """
        raise NotImplementedError

    @abstractmethod
    def get_live_details(self, place_id: str) -> dict[str, Any]:
        """Return the rating, price, hours and contact details.

        These cost more to look up than the basic details. Raises
        PlacesProviderError if the place cannot be loaded.
        """
        raise NotImplementedError
