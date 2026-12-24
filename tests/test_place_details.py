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
        "location": {"latitude": 44.5, "longitude": -69.6},
        "primaryTypeDisplayName": {"text": "Cafe"},
        "businessStatus": "OPERATIONAL",
    }

    assert provider.get_place("place-1") == {
        "id": "place-1",
        "name": "Test Cafe",
        "category": "Cafe",
        "address": "1 Test Street",
        "latitude": 44.5,
        "longitude": -69.6,
        "permanently_closed": False,
    }

    session.get.assert_called_once_with(
        "https://places.googleapis.com/v1/places/place-1",
        headers={
            "X-Goog-Api-Key": "test-api-key",
            "X-Goog-FieldMask": (
                "id,displayName,formattedAddress,location,"
                "primaryTypeDisplayName,businessStatus"
            ),
        },
        timeout=5,
    )


def test_google_place_can_be_permanently_closed(provider, session):
    session.get.return_value.json.return_value = {
        "id": "place-1",
        "businessStatus": "CLOSED_PERMANENTLY",
    }

    assert provider.get_place("place-1")["permanently_closed"] is True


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

    with pytest.raises(PlacesProviderError):
        provider.get_place("unknown-place")
