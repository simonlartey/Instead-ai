// The filters above the results.

import { SEARCH_TIMEOUT_MILLISECONDS, SELECTORS } from "./constants.js";
import { appendConversationMessage } from "./conversation.js";
import {
  applySearchResults,
  hideResultsState,
  showResultsState,
} from "./results.js";
import { searchPlaces } from "./search-api.js";
import { searchState } from "./search-state.js";

const activeResultFilters = new Set();

const FILTER_SETTINGS = Object.freeze({
  budget: {
    priceLevels: [1],
  },
  moderate: {
    priceLevels: [2],
  },
  premium: {
    priceLevels: [3, 4],
  },
  open: {
    openNow: true,
  },
  rated: {
    minimumRating: 4.5,
  },
  nearby: {
    maximumDistanceMiles: 1.5,
  },
});

const METERS_PER_MILE = 1609.344;

export const buildActiveSearchFilters = () => {
  const filters = {};
  const priceLevels = new Set();

  ["budget", "moderate", "premium"].forEach(
    (filterName) => {
      if (!activeResultFilters.has(filterName)) {
        return;
      }

      FILTER_SETTINGS[
        filterName
      ].priceLevels.forEach((priceLevel) => {
        priceLevels.add(priceLevel);
      });
    }
  );

  if (priceLevels.size > 0) {
    filters.price_levels = Array.from(
      priceLevels
    ).sort((first, second) => first - second);
  }

  if (activeResultFilters.has("open")) {
    filters.open_now =
      FILTER_SETTINGS.open.openNow;
  }

  if (activeResultFilters.has("rated")) {
    filters.minimum_rating =
      FILTER_SETTINGS.rated.minimumRating;
  }

  if (activeResultFilters.has("nearby")) {
    filters.max_distance_meters = Math.round(
      FILTER_SETTINGS.nearby
        .maximumDistanceMiles * METERS_PER_MILE
    );
  }

  return filters;
};

export const buildFilterSignature = (filters) =>
  JSON.stringify(filters);

const isKnownNumber = (value) =>
  typeof value === "number" && Number.isFinite(value);

// Places with an unknown detail stay, as they do on the server.
const placeMatchesActiveFilters = (place) => {
  if (activeResultFilters.size === 0) {
    return true;
  }

  const selectedPriceLevels = new Set();

  ["budget", "moderate", "premium"].forEach(
    (filterName) => {
      if (!activeResultFilters.has(filterName)) {
        return;
      }

      FILTER_SETTINGS[
        filterName
      ].priceLevels.forEach((priceLevel) => {
        selectedPriceLevels.add(priceLevel);
      });
    }
  );

  if (selectedPriceLevels.size > 0) {
    if (
      isKnownNumber(place.price_level) &&
      !selectedPriceLevels.has(place.price_level)
    ) {
      return false;
    }
  }

  if (
    activeResultFilters.has("open") &&
    place.open_now === false
  ) {
    return false;
  }

  if (activeResultFilters.has("rated")) {
    if (
      isKnownNumber(place.rating) &&
      place.rating < FILTER_SETTINGS.rated.minimumRating
    ) {
      return false;
    }
  }

  if (activeResultFilters.has("nearby")) {
    if (
      isKnownNumber(place.distance_miles) &&
      place.distance_miles >
        FILTER_SETTINGS.nearby.maximumDistanceMiles
    ) {
      return false;
    }
  }

  return true;
};

const getFilteredSearchPlaces = () =>
  searchState.places.filter(
    placeMatchesActiveFilters
  );

export const normalizeFilterStatus = (
  filterStatus
) => {
  if (
    !filterStatus ||
    typeof filterStatus !== "object"
  ) {
    return null;
  }

  const mode =
    typeof filterStatus.mode === "string"
      ? filterStatus.mode
      : null;

  if (
    mode !== "exact" &&
    mode !== "fallback" &&
    mode !== "empty"
  ) {
    return null;
  }

  return {
    mode,
    title:
      typeof filterStatus.title === "string"
        ? filterStatus.title.trim()
        : "",
    message:
      typeof filterStatus.message === "string"
        ? filterStatus.message.trim()
        : "",
  };
};

const updateFilterResultsState = (
  filteredPlaces
) => {
  if (
    searchState.places.length === 0 ||
    filteredPlaces.length > 0
  ) {
    hideResultsState();
    return;
  }

  showResultsState({
    title: "No places match these filters",
    message:
      "Remove one or more filters to see additional results.",
  });
};

export const renderFilteredSearchResults = () => {
  if (
    searchState.filterStatus?.mode === "fallback"
  ) {
    applySearchResults(searchState.places);

    showResultsState({
      title:
        searchState.filterStatus.title ||
        "Showing relevant alternatives",
      message:
        searchState.filterStatus.message ||
        (
          "No exact matches were found for every " +
          "selected filter."
        ),
    });

    return;
  }

  const filteredPlaces =
    getFilteredSearchPlaces();

  updateFilterResultsState(filteredPlaces);
  applySearchResults(filteredPlaces);
};

export const resetResultFilters = () => {
  activeResultFilters.clear();

  document
    .querySelectorAll(SELECTORS.filterChip)
    .forEach((chip) => {
      const isAllFilter =
        chip.dataset.filter === "all";

      chip.classList.toggle(
        "filter-chip--active",
        isAllFilter
      );

      chip.setAttribute(
        "aria-pressed",
        String(isAllFilter)
      );
    });
};

export const syncResultFilters = (filters) => {
  resetResultFilters();

  if (
    !filters ||
    typeof filters !== "object" ||
    Array.isArray(filters)
  ) {
    searchState.filterSignature = "";
    return;
  }

  const priceLevels = Array.isArray(
    filters.price_levels
  )
    ? new Set(
        filters.price_levels
          .map(Number)
          .filter(Number.isFinite)
      )
    : new Set();

  if (priceLevels.has(1)) {
    activeResultFilters.add("budget");
  }

  if (priceLevels.has(2)) {
    activeResultFilters.add("moderate");
  }

  if (
    priceLevels.has(3) ||
    priceLevels.has(4)
  ) {
    activeResultFilters.add("premium");
  }

  if (filters.open_now === true) {
    activeResultFilters.add("open");
  }

  if (
    Number(filters.minimum_rating) ===
    FILTER_SETTINGS.rated.minimumRating
  ) {
    activeResultFilters.add("rated");
  }

  const nearbyDistanceMeters = Math.round(
    FILTER_SETTINGS.nearby
      .maximumDistanceMiles * METERS_PER_MILE
  );

  if (
    Number(filters.max_distance_meters) ===
    nearbyDistanceMeters
  ) {
    activeResultFilters.add("nearby");
  }

  document
    .querySelectorAll(SELECTORS.filterChip)
    .forEach((chip) => {
      const filterName = chip.dataset.filter;
      const isActive =
        filterName === "all"
          ? activeResultFilters.size === 0
          : activeResultFilters.has(filterName);

      chip.classList.toggle(
        "filter-chip--active",
        isActive
      );

      chip.setAttribute(
        "aria-pressed",
        String(isActive)
      );
    });

  searchState.filterSignature =
    buildFilterSignature(filters);
};

const refreshSearchWithActiveFilters = async () => {
  if (
    typeof searchState.query !== "string" ||
    !searchState.query.trim()
  ) {
    renderFilteredSearchResults();
    return;
  }

  const activeFilters = buildActiveSearchFilters();
  const filterSignature = buildFilterSignature(
    activeFilters
  );

  if (filterSignature === searchState.filterSignature) {
    return;
  }

  const status = document.querySelector(
    SELECTORS.searchStatus
  );

  const requestId = ++searchState.requestId;
  const controller = new AbortController();

  const timeoutId = window.setTimeout(
    () => controller.abort(),
    SEARCH_TIMEOUT_MILLISECONDS
  );

  if (status) {
    status.textContent =
      activeResultFilters.size > 0
        ? "Applying search filters."
        : "Removing search filters.";
  }

  try {
    const searchResponse = await searchPlaces(
      searchState.query,
      {
        signal: controller.signal,
        filters: activeFilters,
      }
    );

    if (requestId !== searchState.requestId) {
      return;
    }

    searchState.filterSignature = filterSignature;

    searchState.sessionId =
      typeof searchResponse.search_id === "string"
        ? searchResponse.search_id
        : null;

    if (
      typeof searchResponse.assistant_response === "string" &&
      searchResponse.assistant_response.trim()
    ) {
      appendConversationMessage({
        role: "assistant",
        text: searchResponse.assistant_response.trim(),
      });
    }

    searchState.places = Array.isArray(
      searchResponse.results
    )
      ? [...searchResponse.results]
      : [];

    searchState.filterStatus =
      normalizeFilterStatus(
        searchResponse.filter_status
      );

    if (searchState.places.length === 0) {
      applySearchResults([]);

      showResultsState({
        title:
          searchState.filterStatus?.title ||
          (
            activeResultFilters.size > 0
              ? "No places match these filters"
              : "No matching places found"
          ),
        message:
          searchState.filterStatus?.message ||
          (
            activeResultFilters.size > 0
              ? (
                  "Remove one or more filters to see " +
                  "additional results."
                )
              : (
                  "Try changing your wording or " +
                  "broadening your search."
                )
          ),
      });

      if (status) {
        status.textContent =
          "Search complete. No matching places found.";
      }

      return;
    }

    hideResultsState();
    renderFilteredSearchResults();

    if (status) {
      status.textContent =
        `Search complete. Found ` +
        `${searchResponse.result_count} results.`;
    }
  } catch (error) {
    if (requestId !== searchState.requestId) {
      return;
    }

    const requestTimedOut =
      error instanceof Error &&
      error.name === "AbortError";

    showResultsState({
      title: "Could not update the results",
      message: requestTimedOut
        ? "The filtered search took too long. Please try again."
        : (
            error instanceof Error &&
            error.message
              ? error.message
              : "The filters could not be applied."
          ),
      isError: true,
    });

    if (status) {
      status.textContent =
        "Could not apply the selected filters.";
    }
  } finally {
    window.clearTimeout(timeoutId);
  }
};

export const initializeFilterChips = () => {
  const filterChips = document.querySelectorAll(
    SELECTORS.filterChip
  );

  filterChips.forEach((chip) => {
    chip.addEventListener("click", () => {
      const filterName = chip.dataset.filter;

      if (!filterName) {
        return;
      }

      if (filterName === "all") {
        resetResultFilters();
        void refreshSearchWithActiveFilters();
        return;
      }

      const allFilter = document.querySelector(
        '[data-filter="all"]'
      );

      if (activeResultFilters.has(filterName)) {
        activeResultFilters.delete(filterName);
        chip.classList.remove(
          "filter-chip--active"
        );
        chip.setAttribute(
          "aria-pressed",
          "false"
        );
      } else {
        activeResultFilters.add(filterName);
        chip.classList.add(
          "filter-chip--active"
        );
        chip.setAttribute(
          "aria-pressed",
          "true"
        );
      }

      const hasActiveFilters =
        activeResultFilters.size > 0;

      allFilter?.classList.toggle(
        "filter-chip--active",
        !hasActiveFilters
      );

      allFilter?.setAttribute(
        "aria-pressed",
        String(!hasActiveFilters)
      );

      void refreshSearchWithActiveFilters();
    });
  });
};
