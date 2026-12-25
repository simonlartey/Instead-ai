// Shows what a search found, in the list, the map and the details.

import { createInspectorResult, createRecommendationCard } from "./cards.js";
import { SELECTORS } from "./constants.js";
import { loadStudentDeals } from "./deals.js";
import { hydrateDashboardIcons } from "./dom.js";
import { activateInspectorTab } from "./inspector.js";
import {
  clearMapMarkers,
  renderMapMarkers,
  updateSelectedMapMarker,
} from "./map.js";
import {
  clearSelectedPlaceDetails,
  updatePlaceDetails,
} from "./place-details.js";
import { updateCurrentPlaces } from "./places.js";
import {
  keepDetailsOfSavedPlaces,
  updateSavedPlaceButtons,
} from "./saved-state.js";
import { searchState } from "./search-state.js";
import { loadPlaceTips } from "./tips.js";
import { recordPlaceAction } from "./usage.js";

const renderRecommendationCards = (places) => {
  const recommendationList = document.querySelector(
    SELECTORS.recommendationList
  );

  if (!recommendationList) {
    return;
  }

  recommendationList.replaceChildren(
    ...places.map(createRecommendationCard)
  );

  places.forEach((place) => {
    updateSavedPlaceButtons(place.id);
  });

  initializeRecommendationCards();
  hydrateDashboardIcons();
};

const renderInspectorResults = (places) => {
  const resultsList = document.querySelector(
    SELECTORS.inspectorResultsList
  );

  if (!resultsList) {
    return;
  }

  resultsList.replaceChildren(
    ...places.map(createInspectorResult)
  );

  initializeInspectorResults();
};

const selectPlace = (placeId) => {
  document
    .querySelectorAll(SELECTORS.recommendationCard)
    .forEach((card) => {
      card.classList.toggle(
        "recommendation-card--selected",
        card.dataset.placeId === placeId
      );
    });

  document
    .querySelectorAll(SELECTORS.placeResult)
    .forEach((result) => {
      result.classList.toggle(
        "inspector-result-item--active",
        result.dataset.placeResult === placeId
      );
    });

  updateSelectedMapMarker(placeId);

  updatePlaceDetails(placeId);
};

// The app selects the first result by itself, so only a person's own
// choice is counted as opening a place.
const openPlace = (placeId) => {
  recordPlaceAction("place_open", placeId);
  selectPlace(placeId);
};

export const initializeRecommendationCards = () => {
  document
    .querySelectorAll(SELECTORS.recommendationCard)
    .forEach((card) => {
      card.addEventListener("click", (event) => {
        if (event.target.closest("button, a")) {
          return;
        }

        openPlace(card.dataset.placeId);
      });

      card.addEventListener("keydown", (event) => {
        if (event.target.closest("button, a, input, select, textarea")) {
          return;
        }

        if (event.key !== "Enter" && event.key !== " ") {
          return;
        }

        event.preventDefault();
        openPlace(card.dataset.placeId);
      });
    });
};

export const initializeInspectorResults = () => {
  document
    .querySelectorAll(SELECTORS.placeResult)
    .forEach((result) => {
      result.addEventListener("click", () => {
        openPlace(result.dataset.placeResult);
        activateInspectorTab("map");
      });
    });
};

export const setSearchLoadingState = (isLoading) => {
  const progress = document.querySelector(
    SELECTORS.searchProgress
  );
  const title = document.querySelector(
    SELECTORS.searchProgressTitle
  );
  const progressStatus = document.querySelector(
    SELECTORS.searchProgressStatus
  );

  if (!progress || !title || !progressStatus) {
    return;
  }

  progress.setAttribute(
    "aria-busy",
    String(isLoading)
  );

  title.textContent = isLoading
    ? "Searching local businesses..."
    : "Local business search complete";

  progressStatus.textContent = isLoading
    ? "Searching"
    : "Complete";

  setSearchProgressItemsState(
    isLoading ? "active" : "complete"
  );
};

export const setSearchProgressItemsState = (state) => {
  document
    .querySelectorAll(SELECTORS.searchProgressItems)
    .forEach((item) => {
      item.dataset.progressState = state;
    });
};

export const setSearchErrorState = () => {
  const progress = document.querySelector(
    SELECTORS.searchProgress
  );
  const title = document.querySelector(
    SELECTORS.searchProgressTitle
  );
  const progressStatus = document.querySelector(
    SELECTORS.searchProgressStatus
  );

  if (!progress || !title || !progressStatus) {
    return;
  }

  progress.setAttribute("aria-busy", "false");
  title.textContent = "Local business search unavailable";
  progressStatus.textContent = "Error";
  setSearchProgressItemsState("error");
};

export const hideResultsState = () => {
  const state = document.querySelector(
    SELECTORS.resultsState
  );

  if (state) {
    state.hidden = true;
    state.classList.remove(
      "dashboard-results-state--error"
    );
  }
};

export const showResultsState = ({
  title,
  message,
  isError = false,
}) => {
  const state = document.querySelector(
    SELECTORS.resultsState
  );
  const titleElement = document.querySelector(
    SELECTORS.resultsStateTitle
  );
  const messageElement = document.querySelector(
    SELECTORS.resultsStateMessage
  );

  if (!state || !titleElement || !messageElement) {
    return;
  }

  titleElement.textContent = title;
  messageElement.textContent = message;

  state.classList.toggle(
    "dashboard-results-state--error",
    isError
  );

  state.hidden = false;
  hydrateDashboardIcons();
};

export const applySearchResults = (places) => {
  const normalizedPlaces =
    updateCurrentPlaces(places);

  keepDetailsOfSavedPlaces(normalizedPlaces);
  renderRecommendationCards(normalizedPlaces);
  renderInspectorResults(normalizedPlaces);
  void loadPlaceTips(normalizedPlaces);
  void loadStudentDeals();

  if (normalizedPlaces.length > 0) {
    void renderMapMarkers(
      normalizedPlaces,
      openPlace
    ).then(() => {
      selectPlace(normalizedPlaces[0].id);
    });
  } else {
    clearMapMarkers();
    clearSelectedPlaceDetails();
  }
};

export const clearSearchResults = () => {
  searchState.places = [];
  searchState.filterStatus = null;
  applySearchResults([]);
};
