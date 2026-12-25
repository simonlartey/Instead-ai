// The map from Google with a marker for each place.

import { SELECTORS } from "./constants.js";
import { selectedLocation } from "./location.js";

let dashboardMap = null;
let mapsLibraryPromise = null;
let placeMapMarkers = new Map();
let selectedMapPlaceId = null;

export const loadGoogleMapsLibrary = () => {
  if (mapsLibraryPromise) {
    return mapsLibraryPromise;
  }

  const container = document.querySelector(
    SELECTORS.mapContainer
  );

  const apiKey =
    container?.dataset.mapsApiKey?.trim();

  if (!container || !apiKey) {
    return Promise.reject(
      new Error("Google Maps is not configured.")
    );
  }

  if (window.google?.maps?.importLibrary) {
    mapsLibraryPromise = Promise.resolve(
      window.google.maps
    );

    return mapsLibraryPromise;
  }

  mapsLibraryPromise = new Promise(
    (resolve, reject) => {
      const callbackName =
        "__insteadGoogleMapsLoaded";

      const script = document.createElement("script");

      const params = new URLSearchParams({
        key: apiKey,
        callback: callbackName,
        loading: "async",
        v: "weekly",
      });

      window[callbackName] = () => {
        delete window[callbackName];

        if (!window.google?.maps?.importLibrary) {
          mapsLibraryPromise = null;

          reject(
            new Error(
              "Google Maps loaded without the expected API."
            )
          );

          return;
        }

        resolve(window.google.maps);
      };

      script.src =
        "https://maps.googleapis.com/maps/api/js?" +
        params.toString();

      script.async = true;
      script.defer = true;

      script.addEventListener("error", () => {
        delete window[callbackName];
        mapsLibraryPromise = null;
        script.remove();

        reject(
          new Error("Google Maps could not load.")
        );
      });

      document.head.append(script);
    }
  );

  return mapsLibraryPromise;
};

const initializeInteractiveMap = async () => {
  const container = document.querySelector(
    SELECTORS.mapContainer
  );

  const state = document.querySelector(
    SELECTORS.mapState
  );

  if (!container) {
    return null;
  }

  if (dashboardMap) {
    return dashboardMap;
  }

  if (state) {
    state.textContent =
      "Loading interactive map...";
    state.classList.remove(
      "map-loading-state--error"
    );
  }

  try {
    await loadGoogleMapsLibrary();

    const { Map } =
      await window.google.maps.importLibrary(
        "maps"
      );

    const { ColorScheme } =
      await window.google.maps.importLibrary(
        "core"
      );

    const mapOptions = {
      center: {
        lat: selectedLocation.latitude,
        lng: selectedLocation.longitude,
      },
      zoom: 13,
      colorScheme: ColorScheme.DARK,
      disableDefaultUI: true,
      zoomControl: true,
      clickableIcons: false,
    };

    const mapId =
      container.dataset.mapId?.trim();

    if (mapId) {
      mapOptions.mapId = mapId;
    }

    dashboardMap = new Map(
      container,
      mapOptions
    );

    state?.remove();

    return dashboardMap;
  } catch (error) {
    mapsLibraryPromise = null;

    if (state) {
      state.textContent =
        "The interactive map is temporarily unavailable.";

      state.classList.add(
        "map-loading-state--error"
      );
    }

    console.error(
      "Instead map failed to load:",
      error
    );

    return null;
  }
};

const getPlaceCoordinates = (place) => {
  const latitude = Number(place?.latitude);
  const longitude = Number(place?.longitude);

  if (
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude)
  ) {
    return null;
  }

  return {
    lat: latitude,
    lng: longitude,
  };
};

export const clearMapMarkers = () => {
  placeMapMarkers.forEach(({ marker }) => {
    marker.map = null;
  });

  placeMapMarkers.clear();
  selectedMapPlaceId = null;
};

export const moveMapToSelectedLocation = () => {
  if (!dashboardMap) {
    return;
  }

  dashboardMap.setCenter({
    lat: selectedLocation.latitude,
    lng: selectedLocation.longitude,
  });

  dashboardMap.setZoom(13);
};

export const updateSelectedMapMarker = (placeId) => {
  selectedMapPlaceId = placeId;

  placeMapMarkers.forEach(
    ({ marker, pin }, markerPlaceId) => {
      const isSelected =
        markerPlaceId === placeId;

      pin.background = isSelected
        ? "#d88a22"
        : "#16252d";

      pin.borderColor = isSelected
        ? "#f7b84b"
        : "#d88a22";

      pin.glyphColor = "#ffffff";

      marker.zIndex = isSelected ? 1000 : 1;
    }
  );

  const selectedMarker =
    placeMapMarkers.get(placeId);

  if (selectedMarker && dashboardMap) {
    dashboardMap.panTo(
      selectedMarker.position
    );
  }
};

export const renderMapMarkers = async (places, openPlace) => {
  const map = await initializeInteractiveMap();

  if (!map) {
    return;
  }

  clearMapMarkers();

  const validPlaces = places
    .filter((place) => getPlaceCoordinates(place))
    .filter((place) => {
      const distance = Number(place.distance_miles);

      return (
        !Number.isFinite(distance) ||
        distance <= 25
      );
    });

  if (validPlaces.length === 0) {
    return;
  }

  const { AdvancedMarkerElement, PinElement } =
    await window.google.maps.importLibrary(
      "marker"
    );

  const bounds =
    new window.google.maps.LatLngBounds();

  validPlaces.forEach((place, index) => {
    const position = getPlaceCoordinates(place);

    const pin = new PinElement({
      glyph: String(index + 1),
      background: "#16252d",
      borderColor: "#d88a22",
      glyphColor: "#ffffff",
      scale: 1.05,
    });

    const marker = new AdvancedMarkerElement({
      map,
      position,
      title: place.name,
      content: pin.element,
      gmpClickable: true,
    });

    marker.addListener("click", () => {
      openPlace(place.id);
    });

    placeMapMarkers.set(place.id, {
      marker,
      pin,
      position,
    });

    bounds.extend(position);
  });

  if (validPlaces.length === 1) {
    map.setCenter(
      getPlaceCoordinates(validPlaces[0])
    );
    map.setZoom(15);
  } else {
    map.fitBounds(bounds, 48);
  }
};
