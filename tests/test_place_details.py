from unittest.mock import Mock

import pytest
import requests

from app.providers.places.errors import PlacesProviderError
from app.providers.places.google_provider import GooglePlacesProvider
from app.providers.places.mock_provider import MockPlacesProvider


@pytest.fixture
def session():
    return Mock()


@pytest.fixture
def provider(session):
    return GooglePlacesProvider(
        api_key="test-api-key",
        timeout_seconds=5,
        session=session,
    )


def test_google_place_is_looked_up_with_few_fields(
    provider,
    session,
):
    session.get.return_value.json.return_value = {
        "id": "newer-id",
        "displayName": {"text": "Test Cafe"},
        "formattedAddress": "1 Test Street",
        "addressComponents": [
            {"longText": "Boston", "types": ["locality", "political"]},
            {
                "longText": "Massachusetts",
                "shortText": "MA",
                "types": ["administrative_area_level_1"],
            },
        ],
        "location": {"latitude": 44.5, "longitude": -69.6},
        "primaryTypeDisplayName": {"text": "Cafe"},
        "businessStatus": "OPERATIONAL",
        "photos": [
            {
                "name": f"places/place-1/photos/{number}",
                "widthPx": 800,
                "heightPx": 600,
                "authorAttributions": [{"displayName": "Sam"}],
            }
            for number in range(2)
        ],
    }

    assert provider.get_place("place-1") == {
        "id": "place-1",
        "name": "Test Cafe",
        "category": "Cafe",
        "address": "1 Test Street",
        "city": "Boston, MA",
        "latitude": 44.5,
        "longitude": -69.6,
        "permanently_closed": False,
        "photos": [
            {
                "name": "places/place-1/photos/0",
                "width": 800,
                "height": 600,
                "author_attributions": [{"displayName": "Sam"}],
            }
        ],
    }

    session.get.assert_called_once_with(
        "https://places.googleapis.com/v1/places/place-1",
        headers={
            "X-Goog-Api-Key": "test-api-key",
            "X-Goog-FieldMask": (
                "id,photos,displayName,formattedAddress,"
                "addressComponents,location,"
                "primaryTypeDisplayName,businessStatus"
            ),
        },
        timeout=5,
    )


def test_live_details_ask_only_for_what_costs_more(provider, session):
    session.get.return_value.json.return_value = {
        "id": "newer-id",
        "rating": 4.5,
        "userRatingCount": 120,
        "priceLevel": "PRICE_LEVEL_MODERATE",
        "currentOpeningHours": {"openNow": True},
        "nationalPhoneNumber": "(555) 010-0100",
        "websiteUri": "https://example.com",
        "googleMapsUri": "https://maps.google.com/?cid=1",
    }

    assert provider.get_live_details("place-1") == {
        "id": "place-1",
        "rating": 4.5,
        "review_count": 120,
        "price_level": 2,
        "open_now": True,
        "phone": "(555) 010-0100",
        "website": "https://example.com",
        "maps_url": "https://maps.google.com/?cid=1",
    }
    assert session.get.call_args.kwargs["headers"][
        "X-Goog-FieldMask"
    ] == (
        "id,rating,userRatingCount,priceLevel,"
        "currentOpeningHours.openNow,nationalPhoneNumber,websiteUri,"
        "googleMapsUri"
    )


@pytest.mark.parametrize(
    ("components", "city"),
    (
        (None, None),
        (["Boston"], None),
        ([{"longText": "Brooklyn", "types": ["sublocality_level_1"]}], "Brooklyn"),
        (
            [
                {"longText": "Queens County", "types": ["administrative_area_level_2"]},
                {"longText": "New York", "types": ["locality"]},
            ],
            "New York",
        ),
    ),
)
def test_a_city_is_found_in_the_address(
    provider,
    session,
    components,
    city,
):
    session.get.return_value.json.return_value = {
        "id": "place-1",
        "addressComponents": components,
    }

    assert provider.get_place("place-1")["city"] == city


def test_google_place_can_be_permanently_closed(provider, session):
    session.get.return_value.json.return_value = {
        "id": "place-1",
        "businessStatus": "CLOSED_PERMANENTLY",
    }

    place = provider.get_place("place-1")

    assert place["permanently_closed"] is True
    assert place["photos"] == []


@pytest.mark.parametrize(
    "error",
    (requests.Timeout(), requests.HTTPError("404")),
)
def test_google_place_request_failures_are_reported(
    provider,
    session,
    error,
):
    session.get.return_value.raise_for_status.side_effect = error

    with pytest.raises(PlacesProviderError, match="request failed"):
        provider.get_place("place-1")


@pytest.mark.parametrize(
    "result",
    (
        {"return_value": []},
        {"return_value": {}},
        {"side_effect": ValueError()},
    ),
)
def test_invalid_google_place_details_are_reported(
    provider,
    session,
    result,
):
    session.get.return_value.json = Mock(**result)

    with pytest.raises(PlacesProviderError, match="invalid place"):
        provider.get_place("place-1")


def test_mock_place_can_be_looked_up():
    provider = MockPlacesProvider()

    place = provider.get_place("sample-barber-two")

    assert place["name"] == "Sample Barber Two"
    assert place["permanently_closed"] is False
    assert place["photos"] == []

    with pytest.raises(PlacesProviderError):
        provider.get_place("unknown-place")
