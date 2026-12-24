from datetime import datetime, timedelta, timezone
from math import asin, cos, radians, sin, sqrt
from typing import Any
from urllib.parse import quote, urlparse

import requests

from app.providers.places.base import LIVE_DETAILS, PlacesProvider
from app.providers.places.errors import PlacesProviderError
from app.services.opening_times import read_opening_hours


class GooglePlacesProvider(PlacesProvider):
    """Search Google Places and normalize results for Instead."""

    SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
    PHOTO_BASE_URL = "https://places.googleapis.com/v1"
    DETAILS_URL = "https://places.googleapis.com/v1/places"

    FIELD_MASK = ",".join(
        (
            "places.id",
            "places.displayName",
            "places.formattedAddress",
            "places.addressComponents",
            "places.location",
            "places.primaryType",
            "places.primaryTypeDisplayName",
            "places.types",
            "places.rating",
            "places.userRatingCount",
            "places.priceLevel",
            "places.currentOpeningHours.openNow",
            "places.currentOpeningHours.periods",
            "places.currentOpeningHours.weekdayDescriptions",
            "places.regularOpeningHours.periods",
            "places.regularOpeningHours.weekdayDescriptions",
            "places.utcOffsetMinutes",
            "places.nationalPhoneNumber",
            "places.websiteUri",
            "places.googleMapsUri",
            "places.photos",
        )
    )

    # Ratings, hours and contact details would make each lookup
    # cost more. Photos do not.
    DETAILS_FIELD_MASK = ",".join(
        (
            "id",
            "photos",
            "displayName",
            "formattedAddress",
            "addressComponents",
            "location",
            "primaryTypeDisplayName",
            "businessStatus",
        )
    )

    # Google charges more for these, so they are loaded only for the
    # places on screen.
    LIVE_FIELD_MASK = ",".join(
        (
            "id",
            "rating",
            "userRatingCount",
            "priceLevel",
            "currentOpeningHours.openNow",
            "nationalPhoneNumber",
            "websiteUri",
            "googleMapsUri",
        )
    )

    # Finding an ID is free, and these details are the cheapest ones.
    POINT_FIELD_MASK = "id,location,formattedAddress"

    # Google does not give every place a locality.
    CITY_TYPES = (
        "locality",
        "postal_town",
        "sublocality_level_1",
        "administrative_area_level_3",
        "administrative_area_level_2",
    )

    DEFAULT_RADIUS_METERS = 10000
    # The widest that Google accepts.
    POINT_RADIUS_METERS = 50000

    PRICE_LEVELS = {
        "PRICE_LEVEL_FREE": 1,
        "PRICE_LEVEL_INEXPENSIVE": 1,
        "PRICE_LEVEL_MODERATE": 2,
        "PRICE_LEVEL_EXPENSIVE": 3,
        "PRICE_LEVEL_VERY_EXPENSIVE": 4,
    }

    def __init__(
        self,
        api_key: str,
        timeout_seconds: float = 10,
        session: requests.Session | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ValueError("Google Places API key is required.")

        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.session = session or requests.Session()

    def search(
        self,
        query: str,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_meters: int | None = None,
    ) -> list[dict[str, Any]]:
        places = self._search_text(
            {"textQuery": query, "pageSize": 10},
            self.FIELD_MASK,
            latitude,
            longitude,
            radius_meters or self.DEFAULT_RADIUS_METERS,
        )

        return [
            {
                **self._normalize_place(
                    place,
                    origin_latitude=latitude,
                    origin_longitude=longitude,
                ),
                # Left out before the results are shown.
                "opening_hours": read_opening_hours(place),
            }
            for place in places
            if isinstance(place, dict)
        ]

    def find_point(
        self,
        name: str,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> dict[str, Any] | None:
        places = self._search_text(
            {"textQuery": name, "pageSize": 1},
            "places.id",
            latitude,
            longitude,
            self.POINT_RADIUS_METERS,
        )

        if not places or not isinstance(places[0], dict):
            return None

        place_id = places[0].get("id")

        if not isinstance(place_id, str) or not place_id:
            return None

        place = self._normalize_place(
            self._fetch_place(place_id, self.POINT_FIELD_MASK)
        )

        if place["latitude"] is None or place["longitude"] is None:
            return None

        return {
            field: place[field]
            for field in ("latitude", "longitude", "address")
        }

    def _search_text(
        self,
        payload: dict[str, Any],
        field_mask: str,
        latitude: float | None,
        longitude: float | None,
        radius_meters: int,
    ) -> list[Any]:
        """Send a text search that favors places around a point."""

        if latitude is not None and longitude is not None:
            payload["locationBias"] = {
                "circle": {
                    "center": {
                        "latitude": latitude,
                        "longitude": longitude,
                    },
                    "radius": float(radius_meters),
                }
            }

        try:
            response = self.session.post(
                self.SEARCH_URL,
                headers={
                    "Content-Type": "application/json",
                    "X-Goog-Api-Key": self.api_key,
                    "X-Goog-FieldMask": field_mask,
                },
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except requests.RequestException as error:
            raise PlacesProviderError(
                "Google Places search failed."
            ) from error

        try:
            response_data = response.json()
        except ValueError as error:
            raise PlacesProviderError(
                "Google Places returned an invalid response."
            ) from error

        if not isinstance(response_data, dict):
            raise PlacesProviderError(
                "Google Places returned an invalid response."
            )

        places = response_data.get("places", [])

        if not isinstance(places, list):
            raise PlacesProviderError(
                "Google Places returned malformed place data."
            )

        return places

    def get_place(self, place_id: str) -> dict[str, Any]:
        place = self._fetch_place(place_id, self.DETAILS_FIELD_MASK)
        details = self._normalize_place(place)

        return {
            "id": place_id,
            "name": details["name"],
            "category": details["category"],
            "address": details["address"],
            "city": details["city"],
            "latitude": details["latitude"],
            "longitude": details["longitude"],
            "permanently_closed": (
                place.get("businessStatus") == "CLOSED_PERMANENTLY"
            ),
            "photos": details["photos"][:1],
        }

    def get_live_details(self, place_id: str) -> dict[str, Any]:
        details = self._normalize_place(
            self._fetch_place(place_id, self.LIVE_FIELD_MASK)
        )

        return {
            **{name: details[name] for name in LIVE_DETAILS},
            "id": place_id,
        }

    def _fetch_place(
        self,
        place_id: str,
        field_mask: str,
    ) -> dict[str, Any]:
        """
        Look up one place.

        Google may answer with a newer ID than the saved one, so
        callers return the ID that was asked for.
        """

        try:
            response = self.session.get(
                f"{self.DETAILS_URL}/{quote(place_id, safe='')}",
                headers={
                    "X-Goog-Api-Key": self.api_key,
                    "X-Goog-FieldMask": field_mask,
                },
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except requests.RequestException as error:
            raise PlacesProviderError(
                "Google Places details request failed."
            ) from error

        try:
            place = response.json()
        except ValueError as error:
            raise PlacesProviderError(
                "Google Places returned invalid place details."
            ) from error

        if not isinstance(place, dict) or not place.get("id"):
            raise PlacesProviderError(
                "Google Places returned invalid place details."
            )

        return place

    def get_photo_url(
        self,
        photo_name: str,
        max_width: int = 800,
    ) -> str:
        if not self._is_valid_photo_name(photo_name):
            raise ValueError("Invalid Google Places photo name.")

        if not isinstance(max_width, int) or not 1 <= max_width <= 4800:
            raise ValueError(
                "Photo width must be between 1 and 4800 pixels."
            )

        encoded_photo_name = "/".join(
            quote(segment, safe="")
            for segment in photo_name.split("/")
        )

        media_url = (
            f"{self.PHOTO_BASE_URL}/"
            f"{encoded_photo_name}/media"
        )

        try:
            response = self.session.get(
                media_url,
                params={
                    "key": self.api_key,
                    "maxWidthPx": max_width,
                    "skipHttpRedirect": "true",
                },
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
        except requests.RequestException as error:
            raise PlacesProviderError(
                "Google Places photo request failed."
            ) from error

        try:
            response_data = response.json()
        except ValueError as error:
            raise PlacesProviderError(
                "Google Places returned invalid photo data."
            ) from error

        photo_uri = (
            response_data.get("photoUri")
            if isinstance(response_data, dict)
            else None
        )

        if not isinstance(photo_uri, str) or not photo_uri.strip():
            raise PlacesProviderError(
                "Google Places returned invalid photo data."
            )

        parsed_photo_uri = urlparse(photo_uri)

        if (
            parsed_photo_uri.scheme != "https"
            or not parsed_photo_uri.netloc
        ):
            raise PlacesProviderError(
                "Google Places returned invalid photo data."
            )

        return photo_uri

    def _normalize_place(
        self,
        place: dict[str, Any],
        origin_latitude: float | None = None,
        origin_longitude: float | None = None,
    ) -> dict[str, Any]:
        location = place.get("location") or {}
        display_name = place.get("displayName") or {}
        opening_hours = place.get("currentOpeningHours") or {}
        regular_hours = place.get("regularOpeningHours") or {}
        primary_type_display_name = (
            place.get("primaryTypeDisplayName") or {}
        )
        place_latitude = location.get("latitude")
        place_longitude = location.get("longitude")

        distance_miles = self._calculate_distance_miles(
            origin_latitude=origin_latitude,
            origin_longitude=origin_longitude,
            destination_latitude=place_latitude,
            destination_longitude=place_longitude,
        )

        # The current ones include holidays.
        weekday_descriptions = opening_hours.get(
            "weekdayDescriptions"
        ) or regular_hours.get("weekdayDescriptions", [])

        hours = self._get_current_day_hours(
            weekday_descriptions=weekday_descriptions,
            utc_offset_minutes=place.get(
                "utcOffsetMinutes"
            ),
        )

        rating = place.get("rating")
        review_count = place.get("userRatingCount", 0)
        is_open = opening_hours.get("openNow")

        return {
            "id": place.get("id", ""),
            "name": display_name.get(
                "text",
                "Unnamed place",
            ),
            "category": primary_type_display_name.get(
                "text",
                "Local business",
            ),
            "primary_type": place.get("primaryType"),
            "types": self._normalize_types(
                place.get("types")
            ),
            "address": place.get(
                "formattedAddress",
                "Address unavailable",
            ),
            "city": self._get_city(place.get("addressComponents")),
            "latitude": place_latitude,
            "longitude": place_longitude,
            "rating": rating,
            "review_count": review_count,
            "distance_miles": distance_miles,
            "price_level": self._normalize_price_level(
                place.get("priceLevel")
            ),
            "open_now": is_open,
            "hours_text": hours,
            "description": self._build_description(
                name=display_name.get(
                    "text",
                    "This business",
                ),
                rating=rating,
                review_count=review_count,
            ),
            "tags": self._build_tags(
                rating=rating,
                price_level=place.get("priceLevel"),
                is_open=is_open,
            ),
            "match_reasons": self._build_reasons(
                rating=rating,
                review_count=review_count,
                price_level=place.get("priceLevel"),
            ),
            "phone": place.get("nationalPhoneNumber"),
            "website": place.get("websiteUri"),
            "maps_url": place.get("googleMapsUri"),
            "photos": self._normalize_photos(place.get("photos")),
        }

    @staticmethod
    def _normalize_photos(
        photos: object,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        if not isinstance(photos, list):
            return []

        normalized_photos = []

        for photo in photos:
            if not isinstance(photo, dict):
                continue

            name = photo.get("name")

            if not isinstance(name, str) or not name.strip():
                continue

            width = photo.get("widthPx")
            height = photo.get("heightPx")
            author_attributions = photo.get(
                "authorAttributions",
                [],
            )

            normalized_photos.append(
                {
                    "name": name,
                    "width": (
                        width
                        if isinstance(width, int)
                        else None
                    ),
                    "height": (
                        height
                        if isinstance(height, int)
                        else None
                    ),
                    "author_attributions": (
                        author_attributions
                        if isinstance(
                            author_attributions,
                            list,
                        )
                        else []
                    ),
                }
            )

            if len(normalized_photos) >= limit:
                break

        return normalized_photos

    @classmethod
    def _get_city(cls, components: object) -> str | None:
        """Return a city with its state, such as "Boston, MA"."""

        if not isinstance(components, list):
            return None

        by_type = {
            place_type: component
            for component in components
            if isinstance(component, dict)
            for place_type in component.get("types") or ()
        }
        city = next(
            (
                by_type[city_type].get("longText")
                for city_type in cls.CITY_TYPES
                if city_type in by_type
            ),
            None,
        )
        state = by_type.get("administrative_area_level_1", {}).get(
            "shortText"
        )

        return ", ".join(filter(None, (city, state))) or None

    @staticmethod
    def _normalize_types(types: object) -> list[str]:
        if not isinstance(types, list):
            return []

        return [
            place_type
            for place_type in types
            if isinstance(place_type, str)
            and place_type.strip()
        ]

    @staticmethod
    def _is_valid_photo_name(photo_name: object) -> bool:
        if not isinstance(photo_name, str):
            return False

        parts = photo_name.strip().split("/")

        return (
            len(parts) == 4
            and parts[0] == "places"
            and bool(parts[1])
            and parts[2] == "photos"
            and bool(parts[3])
        )

    @staticmethod
    def _calculate_distance_miles(
        origin_latitude: float | None,
        origin_longitude: float | None,
        destination_latitude: float | None,
        destination_longitude: float | None,
    ) -> float | None:
        coordinates = (
            origin_latitude,
            origin_longitude,
            destination_latitude,
            destination_longitude,
        )

        if any(coordinate is None for coordinate in coordinates):
            return None

        earth_radius_miles = 3958.8

        origin_latitude_radians = radians(origin_latitude)
        destination_latitude_radians = radians(destination_latitude)

        latitude_difference = radians(
            destination_latitude - origin_latitude
        )
        longitude_difference = radians(
            destination_longitude - origin_longitude
        )

        haversine_value = (
            sin(latitude_difference / 2) ** 2
            + cos(origin_latitude_radians)
            * cos(destination_latitude_radians)
            * sin(longitude_difference / 2) ** 2
        )

        central_angle = 2 * asin(
            sqrt(haversine_value)
        )

        return round(
            earth_radius_miles * central_angle,
            1,
        )

    @staticmethod
    def _get_current_day_hours(
        weekday_descriptions: list[str],
        utc_offset_minutes: int | None,
        current_utc_time: datetime | None = None,
    ) -> str:
        if not weekday_descriptions:
            return "Hours unavailable"

        if utc_offset_minutes is None:
            return "Hours unavailable"

        utc_time = current_utc_time or datetime.now(
            timezone.utc
        )

        place_time = utc_time + timedelta(
            minutes=utc_offset_minutes
        )

        current_day_name = place_time.strftime("%A")

        for description in weekday_descriptions:
            day_name, separator, _ = description.partition(":")

            if (
                separator
                and day_name.strip().casefold()
                == current_day_name.casefold()
            ):
                return description

        return "Hours unavailable"

    @staticmethod
    def _build_description(
        name: str,
        rating: float | None,
        review_count: int,
    ) -> str:
        if rating is not None:
            return (
                f"{name} is rated {rating} based on "
                f"{review_count} Google reviews."
            )

        return f"{name} matches your local search."

    @classmethod
    def _build_tags(
        cls,
        rating: float | None,
        price_level: str | None,
        is_open: bool | None,
    ) -> list[str]:
        tags = []

        if rating is not None and rating >= 4.5:
            tags.append("Highly rated")

        normalized_price = cls._normalize_price_level(price_level)

        if normalized_price == 1:
            tags.append("Affordable")
        elif normalized_price == 2:
            tags.append("Moderate price")

        if is_open is True:
            tags.append("Open now")

        if not tags:
            tags.append("Local business")

        return tags

    @classmethod
    def _build_reasons(
        cls,
        rating: float | None,
        review_count: int,
        price_level: str | None,
    ) -> list[str]:
        reasons = []

        if rating is not None:
            reasons.append(
                f"Rated {rating} from {review_count} reviews"
            )

        normalized_price = cls._normalize_price_level(
            price_level
        )

        if normalized_price is not None:
            reasons.append(
                f"Price level: {'$' * normalized_price}"
            )

        if not reasons:
            reasons.append(
                "Matches your local search"
            )

        return reasons

    @classmethod
    def _normalize_price_level(
        cls,
        price_level: str | None,
    ) -> int | None:
        return cls.PRICE_LEVELS.get(price_level)
