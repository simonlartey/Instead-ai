// Which places are saved, and the buttons that save and remove them.

import { SEARCH_TIMEOUT_MILLISECONDS, SELECTORS } from "./constants.js";
import { PLACES } from "./places.js";
import { recordPlaceAction } from "./usage.js";

// These two keep the app's old name, because browsers that have not
// been used since then still hold places under them.
const BROWSER_SAVED_PLACE_IDS_KEY =
  "cityguide:saved-place-ids";

const BROWSER_SAVED_PLACES_KEY =
  "cityguide:saved-places";

const SAVED_PLACES_ENDPOINT = "/api/v1/saved-places";
const MAX_SAVED_PLACES = 100;
const SAVED_PLACE_ID_PATTERN = /^[A-Za-z0-9_-]{1,255}$/;

// Newest first.
export let savedPlaceIds = new Set();
let savedPlacesRequest = null;
let savedPlacesMessageTimer = null;
const pendingSavedPlaceIds = new Set();

// Kept until the page is closed. Null means unavailable.
export const savedPlaceDetails = new Map();

export const requestSavedPlaces = async (
  path = "",
  placeIds = null
) => {
  const response = await fetch(
    `${SAVED_PLACES_ENDPOINT}${path}`,
    {
      method: placeIds ? "POST" : "GET",
      headers: {
        "Content-Type": "application/json",
      },
      body: placeIds
        ? JSON.stringify({ place_ids: placeIds })
        : undefined,
      signal: AbortSignal.timeout(
        SEARCH_TIMEOUT_MILLISECONDS
      ),
    }
  );
  const result = await response.json().catch(() => null);

  if (!response.ok || !result) {
    const error = new Error("Saved places request failed.");

    error.userMessage = result?.error?.message;
    throw error;
  }

  return result;
};

const showSavedPlacesMessage = (message) => {
  const element = document.querySelector(
    "[data-saved-places-message]"
  );

  if (!element) {
    return;
  }

  element.textContent = message;
  element.hidden = !message;

  window.clearTimeout(savedPlacesMessageTimer);

  if (message) {
    savedPlacesMessageTimer = window.setTimeout(
      () => showSavedPlacesMessage(""),
      8000
    );
  }
};

export const describeSavedPlacesError = (summary, error) =>
  `${summary} ${
    error.userMessage ||
    "Check your connection and try again."
  }`;

// Older versions kept saved places in the browser, oldest first.
const readBrowserSavedPlaceIds = () => {
  try {
    const placeIds = JSON.parse(
      window.localStorage.getItem(
        BROWSER_SAVED_PLACE_IDS_KEY
      )
    );

    return Array.isArray(placeIds)
      ? placeIds.filter(
          (placeId) =>
            typeof placeId === "string" &&
            SAVED_PLACE_ID_PATTERN.test(placeId)
        )
      : [];
  } catch {
    return [];
  }
};

const replaceBrowserSavedPlaces = (placeIds) => {
  try {
    window.localStorage.removeItem(
      BROWSER_SAVED_PLACES_KEY
    );

    if (placeIds.length > 0) {
      window.localStorage.setItem(
        BROWSER_SAVED_PLACE_IDS_KEY,
        JSON.stringify(placeIds)
      );
    } else {
      window.localStorage.removeItem(
        BROWSER_SAVED_PLACE_IDS_KEY
      );
    }
  } catch (error) {
    console.warn(error);
  }
};

const importBrowserSavedPlaces = async () => {
  const placeIds = readBrowserSavedPlaceIds().filter(
    (placeId) => !savedPlaceIds.has(placeId)
  );
  const room = Math.max(
    MAX_SAVED_PLACES - savedPlaceIds.size,
    0
  );
  const firstImported = Math.max(placeIds.length - room, 0);
  const imported = placeIds.slice(firstImported);
  const leftOver = placeIds.slice(0, firstImported);

  try {
    if (imported.length > 0) {
      const result = await requestSavedPlaces("", imported);

      savedPlaceIds = new Set(result.place_ids);
    }
  } catch (error) {
    console.warn(error);
    showSavedPlacesMessage(
      "Places saved in this browser could not be added to " +
      "your account. They are still in this browser, and " +
      "we will try again next time."
    );

    return;
  }

  replaceBrowserSavedPlaces(leftOver);

  if (leftOver.length > 0) {
    showSavedPlacesMessage(
      "Your account is full. Places saved in this browser " +
      `that were not added: ${leftOver.length}.`
    );
  }
};

export const loadSavedPlaces = () => {
  savedPlacesRequest ||= (async () => {
    try {
      const result = await requestSavedPlaces();

      savedPlaceIds = new Set(result.place_ids);
    } catch (error) {
      // Allow another attempt.
      savedPlacesRequest = null;
      throw error;
    }

    await importBrowserSavedPlaces();
    updateAllSavedPlaceButtons();
  })();

  return savedPlacesRequest;
};

// These details are already loaded, so they need no lookup.
export const keepDetailsOfSavedPlaces = (places) => {
  places.forEach((place) => {
    if (savedPlaceIds.has(place.id)) {
      savedPlaceDetails.set(place.id, place);
    }
  });
};

export const updateSavedPlaceButtons = (placeId) => {
  if (!placeId) {
    return;
  }

  const place =
    PLACES[placeId] || savedPlaceDetails.get(placeId);
  const saved = savedPlaceIds.has(placeId);
  const placeName = place?.name || "place";

  document
    .querySelectorAll(SELECTORS.placeSaveButton)
    .forEach((button) => {
      if (button.dataset.placeId !== placeId) {
        return;
      }

      button.disabled = pendingSavedPlaceIds.has(placeId);

      button.classList.toggle(
        "place-save-control--saved",
        saved
      );

      button.setAttribute(
        "aria-pressed",
        String(saved)
      );

      button.setAttribute(
        "aria-label",
        saved
          ? `Remove ${placeName} from saved places`
          : `Save ${placeName}`
      );

      const label = button.querySelector(
        "[data-place-save-label]"
      );

      if (label) {
        label.textContent = saved ? "Saved" : "Save";
      }
    });
};

const updateAllSavedPlaceButtons = () => {
  const placeIds = Array.from(
    document.querySelectorAll(SELECTORS.placeSaveButton),
    (button) => button.dataset.placeId
  );

  new Set(placeIds).forEach(updateSavedPlaceButtons);
};

const toggleSavedPlace = async (
  placeId,
  { whenSaved, afterwards }
) => {
  if (pendingSavedPlaceIds.has(placeId)) {
    return;
  }

  const shouldSave = !savedPlaceIds.has(placeId);
  const place = PLACES[placeId];

  pendingSavedPlaceIds.add(placeId);
  updateSavedPlaceButtons(placeId);

  try {
    // A late first load must not overwrite this change.
    await loadSavedPlaces().catch(() => {});
    await requestSavedPlaces(
      shouldSave ? "" : "/remove",
      [placeId]
    );

    if (shouldSave) {
      savedPlaceIds = new Set([placeId, ...savedPlaceIds]);

      if (place) {
        savedPlaceDetails.set(placeId, place);
      }

      recordPlaceAction("place_save", placeId);
    } else {
      savedPlaceIds.delete(placeId);
    }

    whenSaved();
    showSavedPlacesMessage("");
  } catch (error) {
    console.warn(error);
    showSavedPlacesMessage(
      describeSavedPlacesError(
        shouldSave
          ? "The place was not saved."
          : "The place was not removed.",
        error
      )
    );
  } finally {
    pendingSavedPlaceIds.delete(placeId);
    updateSavedPlaceButtons(placeId);
  }

  afterwards();
};

export const initializeSavedPlaces = (listeners) => {
  document.addEventListener("click", (event) => {
    const button = event.target.closest(
      SELECTORS.placeSaveButton
    );

    if (!button || button.disabled) {
      return;
    }

    const placeId = button.dataset.placeId;

    if (!placeId) {
      return;
    }

    void toggleSavedPlace(placeId, listeners);
  });

  loadSavedPlaces().catch((error) => {
    console.warn(error);
  });
};

// What the user chose on the page. Kept until the page is closed.
export const savedPlacesView = {
  // The ID of the chosen list, or null for all places.
  list: null,
  search: "",
  city: "",
  category: "",
  sort: "recent",
  openNow: false,
  compact: false,
  // Cities that the user opened or closed, by name.
  opened: new Map(),
  // Cities that show all their places.
  complete: new Set(),
};
