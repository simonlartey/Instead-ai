from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.providers.places.base import PlacesProvider
from app.providers.places.errors import PlacesProviderError


MAX_PARALLEL_LOOKUPS = 10


def look_up_places(
    provider: PlacesProvider,
    place_ids: list[str],
) -> dict[str, dict[str, Any] | None]:
    """Return details for each place, or None where they failed."""

    def look_up(place_id: str) -> dict[str, Any] | None:
        try:
            return provider.get_place(place_id)
        except PlacesProviderError:
            return None

    # Looked up together so slow places do not add up.
    with ThreadPoolExecutor(MAX_PARALLEL_LOOKUPS) as executor:
        return dict(
            zip(place_ids, executor.map(look_up, place_ids))
        )
