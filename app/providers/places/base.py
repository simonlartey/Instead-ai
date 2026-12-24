from abc import ABC, abstractmethod
from typing import Any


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
    def get_place(self, place_id: str) -> dict[str, Any]:
        """Return basic details of one place.

        Raises PlacesProviderError if the place cannot be loaded.
        """
        raise NotImplementedError
