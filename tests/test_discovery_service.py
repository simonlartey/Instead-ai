from typing import Any
from unittest.mock import Mock

import pytest

from app.providers.places.base import PlacesProvider
from app.providers.places.errors import PlacesProviderError
from app.schemas.discovery import DiscoveryRequest
from app.schemas.search import (
    SearchLocation,
    SearchValidationError,
)
from app.services.discovery_service import (
    DiscoveryService,
)


class DiscoveryTestPlacesProvider(PlacesProvider):
    def get_place(self, place_id: str) -> dict[str, Any]:
        raise PlacesProviderError("Not used in these tests.")

    def search(
        self,
        query: str,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> list[dict[str, Any]]:
        return [
            {
                "id": "place-1",
                "name": "Place One",
                "category": "Cafe",
                "photos": [
                    {
                        "name": "places/a/photos/1",
                    }
                ],
            },
            {
                "id": "place-2",
                "name": "Place Two",
                "category": "Restaurant",
                "photos": [
                    {
                        "name": "places/b/photos/2",
                    }
                ],
            },
            {
                "id": "place-3",
                "name": "Place Three",
                "category": "Park",
                "photos": [
                    {
                        "name": "places/c/photos/3",
                    }
                ],
            },
            {
                "id": "place-4",
                "name": "Place Four",
                "category": "Gallery",
                "photos": [
                    {
                        "name": "places/d/photos/4",
                    }
                ],
            },
        ]


def discover(collection, provider=None):
    return DiscoveryService(
        places_provider=provider or DiscoveryTestPlacesProvider()
    ).discover(
        DiscoveryRequest(
            location=SearchLocation(
                latitude=43.6591,
                longitude=-70.2568,
            ),
            collection=collection,
        )
    )


@pytest.mark.parametrize(
    "collection",
    ("trending", "students", "hidden-gems"),
)
def test_discovery_service_returns_one_collection(collection):
    section = discover(collection)

    assert section["id"] == collection
    assert len(section["places"]) == 4
    assert all(
        place["id"] and place["name"] and place["discovery_query"]
        for place in section["places"]
    )


def test_discovery_stops_searching_when_a_collection_is_full():
    provider = Mock(wraps=DiscoveryTestPlacesProvider())

    discover("trending", provider)

    assert provider.search.call_count == 1


def test_discovery_searches_at_most_three_times():
    provider = Mock()
    provider.search.return_value = []

    assert discover("trending", provider)["places"] == []
    assert provider.search.call_count == 3


def test_unknown_collection_is_rejected():
    with pytest.raises(SearchValidationError):
        discover("unknown")
