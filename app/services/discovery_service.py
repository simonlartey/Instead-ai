from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.providers.places.base import PlacesProvider
from app.schemas.discovery import DiscoveryRequest
from app.schemas.search import SearchLocation, SearchValidationError

# What to search for to find a photo for each mood card.
MOOD_PHOTO_QUERIES = {
    "eat": "popular local restaurants and food nearby",
    "relax": "relaxing cafes parks and peaceful places nearby",
    "explore": (
        "interesting attractions activities and "
        "places to explore nearby"
    ),
    "shop": "popular local shops boutiques and markets nearby",
}

DISCOVERY_SECTIONS = (
    {
        "id": "trending",
        "title": "Trending Near You",
        "description": (
            "See what is trending right now."
        ),
        "queries": (
            "popular rooftop restaurants and scenic places",
            "popular cafes and coffee shops",
            "live music and entertainment venues",
        ),
    },
    {
        "id": "students",
        "title": "For Students",
        "description": (
            "Useful picks for your budget and lifestyle."
        ),
        "queries": (
            "quiet study spots with Wi-Fi and outlets",
            "highly rated affordable restaurants for students",
            "casual group hangout places for students",
        ),
    },
    {
        "id": "hidden-gems",
        "title": "Hidden Gems",
        "description": (
            "Local places worth discovering."
        ),
        "queries": (
            "independent bookstores and unique local shops",
            "international markets and specialty food stores",
            "underrated scenic places and local favorites",
        ),
    },
)


class DiscoveryService:
    def __init__(
        self,
        places_provider: PlacesProvider,
    ) -> None:
        self.places_provider = places_provider

    def discover(
        self,
        request: DiscoveryRequest,
    ) -> dict[str, Any]:
        """Search for one collection. Google results are not kept."""

        definition = next(
            (
                section
                for section in DISCOVERY_SECTIONS
                if section["id"] == request.collection
            ),
            None,
        )

        if definition is None:
            raise SearchValidationError(
                "The collection does not exist."
            )

        return self._build_section(
            definition,
            latitude=request.location.latitude,
            longitude=request.location.longitude,
        )

    def find_mood_photos(
        self,
        location: SearchLocation,
    ) -> dict[str, dict[str, Any] | None]:
        """Find a photo of a different place for each mood card."""

        def search(query: str) -> list[dict[str, Any]]:
            return self.places_provider.search(
                query=query,
                latitude=location.latitude,
                longitude=location.longitude,
            )

        with ThreadPoolExecutor(len(MOOD_PHOTO_QUERIES)) as executor:
            results = list(
                executor.map(search, MOOD_PHOTO_QUERIES.values())
            )

        photos = {}
        used_ids = set()

        for mood, places in zip(
            MOOD_PHOTO_QUERIES, results, strict=True
        ):
            place = next(
                (
                    place
                    for place in places
                    if place.get("photos")
                    and place.get("id") not in used_ids
                ),
                None,
            )
            photos[mood] = place["photos"][0] if place else None

            if place:
                used_ids.add(place.get("id"))

        return photos

    def _build_section(
        self,
        definition: dict[str, Any],
        *,
        latitude: float,
        longitude: float,
    ) -> dict[str, Any]:
        selected_places: list[dict[str, Any]] = []
        selected_ids: set[str] = set()
        maximum_places = 4

        for query in definition["queries"]:
            results = self.places_provider.search(
                query=query,
                latitude=latitude,
                longitude=longitude,
            )

            for place in results:
                place_id = place.get("id")

                if (
                    not isinstance(place_id, str)
                    or not place_id
                    or place_id in selected_ids
                ):
                    continue

                normalized_place = place.copy()
                normalized_place["discovery_query"] = (
                    query
                )

                selected_places.append(
                    normalized_place
                )
                selected_ids.add(place_id)

                if (
                    len(selected_places)
                    >= maximum_places
                ):
                    break

            if (
                len(selected_places)
                >= maximum_places
            ):
                break

        return {
            "id": definition["id"],
            "places": selected_places,
        }
