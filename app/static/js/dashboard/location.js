// Where somebody searches: the chosen place, kept in this browser.

import { SELECTORS } from "./constants.js";

const DEFAULT_LOCATION = Object.freeze({
  label: "Waterville, ME",
  latitude: 44.552,
  longitude: -69.6317,
});

const LOCATION_STORAGE_KEY =
  "instead:selected-location";

const OLD_LOCATION_STORAGE_KEY =
  "cityguide:selected-location";

const isValidStoredLocation = (location) =>
  typeof location?.label === "string" &&
  location.label.trim().length > 0 &&
  Number.isFinite(location.latitude) &&
  Number.isFinite(location.longitude) &&
  location.latitude >= -90 &&
  location.latitude <= 90 &&
  location.longitude >= -180 &&
  location.longitude <= 180;

// Earlier versions stored the location under another name.
const moveOldStoredLocation = () => {
  const { localStorage } = window;
  const oldValue = localStorage.getItem(
    OLD_LOCATION_STORAGE_KEY
  );

  if (oldValue === null) {
    return;
  }

  if (localStorage.getItem(LOCATION_STORAGE_KEY) === null) {
    localStorage.setItem(LOCATION_STORAGE_KEY, oldValue);
  }

  localStorage.removeItem(OLD_LOCATION_STORAGE_KEY);
};

const loadStoredLocation = () => {
  try {
    moveOldStoredLocation();

    const storedValue = window.localStorage.getItem(
      LOCATION_STORAGE_KEY
    );

    if (!storedValue) {
      return null;
    }

    const parsedLocation = JSON.parse(storedValue);

    if (!isValidStoredLocation(parsedLocation)) {
      window.localStorage.removeItem(
        LOCATION_STORAGE_KEY
      );

      return null;
    }

    return {
      label: parsedLocation.label.trim(),
      latitude: parsedLocation.latitude,
      longitude: parsedLocation.longitude,
    };
  } catch (error) {
    console.warn(
      "Instead could not restore the saved location:",
      error
    );

    return null;
  }
};

const saveSelectedLocation = (location) => {
  try {
    window.localStorage.setItem(
      LOCATION_STORAGE_KEY,
      JSON.stringify(location)
    );
  } catch (error) {
    console.warn(
      "Instead could not save the selected location:",
      error
    );
  }
};

export let selectedLocation =
  loadStoredLocation() || {
    ...DEFAULT_LOCATION,
  };

export const updateLocationLabels = () => {
  document
    .querySelectorAll(SELECTORS.locationLabel)
    .forEach((element) => {
      element.textContent = selectedLocation.label;
    });
};

const locationListeners = [];

export const whenLocationChanges = (listener) => {
  locationListeners.push(listener);
};

export const setSelectedLocation = ({
  label,
  latitude,
  longitude,
}) => {
  if (
    typeof label !== "string" ||
    !label.trim() ||
    !Number.isFinite(latitude) ||
    !Number.isFinite(longitude)
  ) {
    throw new TypeError(
      "A valid location label and coordinates are required."
    );
  }

  selectedLocation = {
    label: label.trim(),
    latitude,
    longitude,
  };

  saveSelectedLocation(selectedLocation);
  updateLocationLabels();
  locationListeners.forEach((listener) => listener());
};
