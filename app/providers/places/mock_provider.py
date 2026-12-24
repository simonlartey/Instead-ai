from typing import Any

from app.providers.places.base import LIVE_DETAILS, PlacesProvider
from app.providers.places.errors import PlacesProviderError


# Made-up places near Waterville, ME. None is a real business.
MOCK_PLACES: list[dict[str, Any]] = [
    {
        "id": "sample-barber-one",
        "name": "Sample Barber One",
        "category": "Barber shop",
        "address": "1 Sample Street, Waterville, ME 04901",
        "latitude": 44.5578,
        "longitude": -69.6317,
        "rating": 4.9,
        "review_count": 527,
        "distance_miles": 0.4,
        "price_level": 2,
        "open_now": True,
        "hours_text": "Open today: 9:00 AM – 7:00 PM",
        "description": (
            "A highly rated barber studio specializing in textured hair, "
            "fades, curls, and modern styles."
        ),
        "tags": [
            "Textured hair",
            "Highly rated",
            "Walking distance",
        ],
        "match_reasons": [
            "Specializes in textured hair and modern fades",
            "Highly rated by customers",
            "Matches an affordable price range",
            "Close to your location",
        ],
    },
    {
        "id": "sample-barber-two",
        "name": "Sample Barber Two",
        "category": "Barber shop",
        "address": "2 Sample Street, Waterville, ME 04901",
        "latitude": 44.552,
        "longitude": -69.6459,
        "rating": 4.8,
        "review_count": 319,
        "distance_miles": 0.7,
        "price_level": 2,
        "open_now": True,
        "hours_text": "Open today: 10:00 AM – 8:00 PM",
        "description": (
            "A downtown barbershop experienced with curls, coils, "
            "textured styles, and student-friendly services."
        ),
        "tags": [
            "Curls and coils",
            "Student-friendly",
            "Open late",
        ],
        "match_reasons": [
            "Experienced with curls, coils, and textured styles",
            "Offers student-friendly pricing",
            "Strong customer-service ratings",
            "Convenient downtown location",
        ],
    },
    {
        "id": "sample-barber-three",
        "name": "Sample Barber Three",
        "category": "Barber shop",
        "address": "3 Sample Street, Waterville, ME 04901",
        "latitude": 44.565,
        "longitude": -69.6445,
        "rating": 4.7,
        "review_count": 214,
        "distance_miles": 1.1,
        "price_level": 1,
        "open_now": True,
        "hours_text": "Open today: 8:30 AM – 6:30 PM",
        "description": (
            "A budget-friendly barber offering cuts for curls, "
            "waves, and a variety of textured hairstyles."
        ),
        "tags": [
            "Budget-friendly",
            "Curls and waves",
            "Fast availability",
        ],
        "match_reasons": [
            "Budget-friendly pricing",
            "Experience with curls and waves",
            "Fast appointment availability",
            "A strong option for students",
        ],
    },
]


class MockPlacesProvider(PlacesProvider):
    """Return normalized mock places during search development."""

    def search(
        self,
        query: str,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_meters: int | None = None,
    ) -> list[dict[str, Any]]:
        if not query.strip():
            return []

        return [place.copy() for place in MOCK_PLACES]

    def find_point(
        self,
        name: str,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any] | None:
        for place in MOCK_PLACES:
            if place["name"].lower() == name.strip().lower():
                return {
                    field: place[field]
                    for field in ("latitude", "longitude", "address")
                }

        return None

    def get_place(self, place_id: str) -> dict[str, Any]:
        for place in MOCK_PLACES:
            if place["id"] == place_id:
                return {
                    "id": place_id,
                    "name": place["name"],
                    "category": place["category"],
                    "address": place["address"],
                    "city": "Waterville, ME",
                    "latitude": place["latitude"],
                    "longitude": place["longitude"],
                    "permanently_closed": False,
                    "photos": [],
                }

        raise PlacesProviderError("The sample place does not exist.")

    def get_live_details(self, place_id: str) -> dict[str, Any]:
        for place in MOCK_PLACES:
            if place["id"] == place_id:
                return {
                    name: place.get(name) for name in LIVE_DETAILS
                }

        raise PlacesProviderError("The sample place does not exist.")
