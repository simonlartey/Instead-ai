// The panel where somebody chooses where to search.

import { SELECTORS } from "./constants.js";
import { appendConversationMessage } from "./conversation.js";
import { setSelectedLocation } from "./location.js";
import { loadGoogleMapsLibrary } from "./map.js";
import { clearSearchResults } from "./results.js";

const getAddressComponent = (
  addressComponents,
  type,
  nameField = "long_name"
) => {
  if (!Array.isArray(addressComponents)) {
    return null;
  }

  const component = addressComponents.find(
    (item) =>
      Array.isArray(item?.types) &&
      item.types.includes(type)
  );

  const value = component?.[nameField];

  if (
    typeof value !== "string" ||
    !value.trim()
  ) {
    return null;
  }

  return value.trim();
};

const getLocationLabel = async ({
  latitude,
  longitude,
}) => {
  const { Geocoder } =
    await window.google.maps.importLibrary(
      "geocoding"
    );

  const geocoder = new Geocoder();

  const { results } = await geocoder.geocode({
    location: {
      lat: latitude,
      lng: longitude,
    },
  });

  const result = results?.[0];
  const addressComponents =
    result?.address_components;

  const city =
    getAddressComponent(
      addressComponents,
      "locality"
    ) ||
    getAddressComponent(
      addressComponents,
      "postal_town"
    ) ||
    getAddressComponent(
      addressComponents,
      "administrative_area_level_2"
    );

  const state =
    getAddressComponent(
      addressComponents,
      "administrative_area_level_1",
      "short_name"
    ) ||
    getAddressComponent(
      addressComponents,
      "administrative_area_level_1"
    );

  if (city && state) {
    return `${city}, ${state}`;
  }

  if (city) {
    return city;
  }

  if (state) {
    return state;
  }

  if (
    typeof result?.formatted_address === "string" &&
    result.formatted_address.trim()
  ) {
    return result.formatted_address.trim();
  }

  return `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`;
};

const getGeolocationErrorMessage = (error) => {
  if (error?.code === 1) {
    return (
      "Location permission was denied. " +
      "Choose a location manually instead."
    );
  }

  if (error?.code === 2) {
    return (
      "Your current location could not be determined. " +
      "Choose a location manually instead."
    );
  }

  if (error?.code === 3) {
    return (
      "Finding your current location took too long. " +
      "Please try again."
    );
  }

  return "Instead could not access your current location.";
};

export const initializeLocationSelector = () => {
  const selector = document.querySelector(
    SELECTORS.locationSelector
  );

  const panel = document.querySelector(
    SELECTORS.locationPanel
  );

  const autocompleteContainer =
    document.querySelector(
      SELECTORS.locationAutocomplete
    );

  const status = document.querySelector(
    SELECTORS.locationStatus
  );

  const currentLocationButton =
    document.querySelector(
      SELECTORS.currentLocationButton
    );

  if (
    !selector ||
    !panel ||
    !autocompleteContainer ||
    !status ||
    !currentLocationButton
  ) {
    return;
  }

  const setPanelOpen = (isOpen) => {
    panel.hidden = !isOpen;

    selector.setAttribute(
      "aria-expanded",
      String(isOpen)
    );
  };

  selector.addEventListener("click", () => {
    setPanelOpen(panel.hidden);
  });

  document.addEventListener("click", (event) => {
    if (
      panel.hidden ||
      event.target.closest(".location-control")
    ) {
      return;
    }

    setPanelOpen(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || panel.hidden) {
      return;
    }

    setPanelOpen(false);
    selector.focus();
  });

  currentLocationButton.addEventListener(
    "click",
    () => {
      if (!navigator.geolocation) {
        status.textContent =
          "Current-location detection is not supported. " +
          "Choose a location manually instead.";

        return;
      }

      currentLocationButton.disabled = true;
      status.textContent =
        "Finding your current location...";

      navigator.geolocation.getCurrentPosition(
        async ({ coords }) => {
          const latitude = coords.latitude;
          const longitude = coords.longitude;

          try {
            await loadGoogleMapsLibrary();

            const label = await getLocationLabel({
              latitude,
              longitude,
            });

            setSelectedLocation({
              label,
              latitude,
              longitude,
            });

            clearSearchResults();

            status.textContent =
              `Search location changed to ${label}.`;

            appendConversationMessage({
              role: "assistant",
              text:
                `Search location changed to ${label}. ` +
                "Your next search will use this area.",
            });

            setPanelOpen(false);
          } catch (error) {
            const fallbackLabel =
              `${latitude.toFixed(4)}, ${longitude.toFixed(4)}`;

            setSelectedLocation({
              label: fallbackLabel,
              latitude,
              longitude,
            });

            clearSearchResults();

            status.textContent =
              "Your current coordinates were found, but the " +
              "location name could not be determined.";

            appendConversationMessage({
              role: "assistant",
              text:
                `Search location changed to ${fallbackLabel}. ` +
                "Your next search will use this area.",
            });

            setPanelOpen(false);

            console.error(
              "Instead reverse geocoding failed:",
              error
            );
          } finally {
            currentLocationButton.disabled = false;
          }
        },
        (error) => {
          currentLocationButton.disabled = false;
          status.textContent =
            getGeolocationErrorMessage(error);

          console.error(
            "Instead geolocation failed:",
            error
          );
        },
        {
          enableHighAccuracy: false,
          timeout: 10000,
          maximumAge: 300000,
        }
      );
    }
  );

  void loadGoogleMapsLibrary()
    .then(async () => {
      const { PlaceAutocompleteElement } =
        await window.google.maps.importLibrary(
          "places"
        );

      const autocomplete =
        new PlaceAutocompleteElement();

      autocomplete.placeholder =
        "Search for a city or area";

      autocomplete.addEventListener(
        "gmp-select",
        async ({ placePrediction }) => {
          status.textContent =
            "Updating search location...";

          try {
            const place =
              placePrediction.toPlace();

            await place.fetchFields({
              fields: [
                "displayName",
                "formattedAddress",
                "location",
              ],
            });

            const latitude =
              place.location?.lat();

            const longitude =
              place.location?.lng();

            const label =
              place.formattedAddress ||
              place.displayName;

            setSelectedLocation({
              label,
              latitude,
              longitude,
            });

            status.textContent =
              `Search location changed to ${label}.`;

            appendConversationMessage({
              role: "assistant",
              text:
                `Search location changed to ${label}. ` +
                "Your next search will use this area.",
            });

            clearSearchResults();
            setPanelOpen(false);
          } catch (error) {
            status.textContent =
              "Instead could not use that location.";

            console.error(
              "Instead location selection failed:",
              error
            );
          }
        }
      );

      autocompleteContainer.replaceChildren(
        autocomplete
      );
    })
    .catch((error) => {
      status.textContent =
        "Location search is temporarily unavailable.";

      console.error(
        "Instead location autocomplete failed:",
        error
      );
    });
};
