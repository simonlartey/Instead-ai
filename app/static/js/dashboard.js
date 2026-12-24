const SELECTORS = {
  conversation: "#dashboard-conversation",
  profileMenu: "[data-profile-menu]",
  profileMenuTrigger:
    "[data-profile-menu-trigger]",
  profileMenuPopover:
    "[data-profile-menu-popover]",
  locationLabel: "[data-current-location-label]",
  locationSelector: "[data-location-selector]",
  locationPanel: "[data-location-panel]",
  currentLocationButton:
    "[data-current-location-button]",
  locationAutocomplete:
    "[data-location-autocomplete]",
  locationStatus: "[data-location-status]",
  filterChip: "[data-filter]",
  recommendationCard: "[data-recommendation-card]",
  recommendationList: ".recommendation-list",
  mapContainer: "[data-map-container]",
  mapState: "[data-map-state]",
  placeSaveButton: "[data-place-save-button]",
  sidebarShell: "#dashboard-shell",
  dashboardSidebar: "#dashboard-sidebar",
  dashboardInspector: "#dashboard-inspector",
  sidebarToggle: "[data-sidebar-toggle]",
  sidebarToggleIcon: "[data-sidebar-toggle-icon]",
  mobileSidebarToggle: "[data-mobile-sidebar-toggle]",
  sidebarBackdrop: "[data-sidebar-backdrop]",
  inspectorTab: "[data-inspector-tab]",
  inspectorPanel: "[data-inspector-panel]",
  placeResult: "[data-place-result]",
  inspectorResultsList: ".inspector-results-list",
  mobileInspectorToggle: "[data-mobile-inspector-toggle]",
  mobileInspectorClose: "[data-mobile-inspector-close]",
  inspectorBackdrop: "[data-inspector-backdrop]",
  searchForm: "#dashboard-search-form",
  searchInput: "#dashboard-query",
  searchSubmit: "#dashboard-search-submit",
  newChatButton: "[data-new-chat-button]",
  searchStatus: "#dashboard-search-status",
  searchProgress: ".search-progress",
  searchProgressTitle: "#search-progress-title",
  searchProgressStatus: ".search-progress-status",
  searchProgressItems: ".search-progress-list li",
  resultsState: "#dashboard-results-state",
  resultsStateTitle: "[data-results-state-title]",
  resultsStateMessage: "[data-results-state-message]",
  placeHero: "[data-place-hero]",
  placeGallery: "[data-place-gallery]",
  placePhotoAttribution:
    "[data-place-photo-attribution]",
  placeDirectionsAction:
    "[data-place-directions-action]",
  placeCallAction:
    "[data-place-call-action]",
  placeWebsiteAction:
    "[data-place-website-action]",
  dashboardView: "[data-dashboard-view]",
  dashboardNavigation:
    "[data-dashboard-navigation]",
  savedPlacesList:
    "[data-saved-places-list]",
  savedPlacesEmpty:
    "[data-saved-places-empty]",
  savedPlacesExplore:
    "[data-saved-places-explore]",
  discoveryLocation:
    "[data-discovery-location]",
  discoveryMoodGrid:
    "[data-discovery-mood-grid]",
  discoveryCollections:
    "[data-discovery-collections]",
  discoveryQuery:
    "[data-discovery-query]",
  discoveryStatus:
    "[data-discovery-status]",
  discoveryStatusTitle:
    "[data-discovery-status-title]",
  discoveryStatusMessage:
    "[data-discovery-status-message]",
  studentDealsView:
    '[data-dashboard-view="deals"]',
  studentDealsGrid:
    "[data-student-deals-grid]",
  studentDealsState:
    "[data-student-deals-state]",
  studentDealsStateTitle:
    "[data-student-deals-state-title]",
  studentDealsStateMessage:
    "[data-student-deals-state-message]",
  studentDealsCount:
    "[data-student-deals-count]",
  studentDealsSearch:
    "[data-student-deals-search]",
  studentDealFilter:
    "[data-student-deal-filter]",
  openDealSubmission:
    "[data-open-deal-submission]",
  closeDealSubmission:
    "[data-close-deal-submission]",
  dealSubmissionOverlay:
    "[data-deal-submission-overlay]",
  dealSubmissionForm:
    "[data-deal-submission-form]",
  dealSubmissionFeedback:
    "[data-deal-submission-feedback]",
  dealSubmissionSubmit:
    "[data-deal-submission-submit]",
  dealSubmitLabel:
    "[data-deal-submit-label]",
  openDealReview:
    "[data-open-deal-review]",
  closeDealReview:
    "[data-close-deal-review]",
  dealReviewOverlay:
    "[data-deal-review-overlay]",
  dealReviewList:
    "[data-deal-review-list]",
  dealReviewState:
    "[data-deal-review-state]",
  dealReviewStateTitle:
    "[data-deal-review-state-title]",
  dealReviewStateMessage:
    "[data-deal-review-state-message]",
  dealReviewCount:
    "[data-deal-review-count]",
};

const DEFAULT_LOCATION = Object.freeze({
  label: "Waterville, ME",
  latitude: 44.552,
  longitude: -69.6317,
});

const LOCATION_STORAGE_KEY =
  "cityguide:selected-location";

const BROWSER_SAVED_PLACE_IDS_KEY =
  "cityguide:saved-place-ids";

const BROWSER_SAVED_PLACES_KEY =
  "cityguide:saved-places";

const SAVED_PLACES_ENDPOINT = "/api/v1/saved-places";
const SAVED_PLACES_PAGE_SIZE = 10;
const MAX_SAVED_PLACES = 100;
const SAVED_PLACE_ID_PATTERN = /^[A-Za-z0-9_-]{1,255}$/;

// Newest first.
let savedPlaceIds = new Set();
let savedPlacesRequest = null;
let savedPlaceDetailsRequest = null;
let savedPlacesMessageTimer = null;
let visibleSavedPlaceCount = SAVED_PLACES_PAGE_SIZE;
const pendingSavedPlaceIds = new Set();

// Kept until the page is closed. Null means unavailable.
const savedPlaceDetails = new Map();

const SEARCH_TIMEOUT_MILLISECONDS = 30000;

const STUDENT_DEALS_ENDPOINT =
  "/api/v1/deals";

const PENDING_DEALS_ENDPOINT =
  "/api/v1/admin/deals/pending";

const DEAL_MODERATION_ENDPOINT =
  "/api/v1/admin/deals";

let studentDeals = [];
let activeStudentDealFilter = "all";
let studentDealsLoaded = false;
const pendingReviewCounts = { deals: 0, tips: 0 };

const DISCOVERY_MOODS = Object.freeze([
  {
    id: "eat",
    title: "Eat",
    description: "Find something worth craving.",
    icon: "utensils",
    query:
      "Help me find somewhere great to eat nearby",
    tone: "food",
  },
  {
    id: "relax",
    title: "Relax",
    description: "Slow down somewhere comfortable.",
    icon: "coffee",
    query:
      "Find relaxing cafés, parks, or peaceful places nearby",
    tone: "relax",
  },
  {
    id: "explore",
    title: "Explore",
    description: "See something new today.",
    icon: "compass",
    query:
      "Show me interesting places and experiences to explore nearby",
    tone: "explore",
  },
  {
    id: "shop",
    title: "Shop",
    description: "Discover useful and unique local stores.",
    icon: "shopping-bag",
    query:
      "Find interesting local shops and useful stores nearby",
    tone: "shop",
  },
]);

const isValidStoredLocation = (location) =>
  typeof location?.label === "string" &&
  location.label.trim().length > 0 &&
  Number.isFinite(location.latitude) &&
  Number.isFinite(location.longitude) &&
  location.latitude >= -90 &&
  location.latitude <= 90 &&
  location.longitude >= -180 &&
  location.longitude <= 180;

const loadStoredLocation = () => {
  try {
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
      "CityGuide could not restore the saved location:",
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
      "CityGuide could not save the selected location:",
      error
    );
  }
};

const requestSavedPlaces = async (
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

const describeSavedPlacesError = (summary, error) =>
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

const loadSavedPlaces = () => {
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

const updateSavedPlaceButtons = (placeId) => {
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

const toggleSavedPlace = async (placeId) => {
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

  if (activeDashboardView === "saved") {
    void renderSavedPlacesView();
  }
};

const PLACE_LINK_ACTIONS = Object.freeze({
  navigation: "directions",
  "globe-2": "website",
  phone: "call",
});

const recordPlaceAction = (action, placeId) => {
  if (!placeId) {
    return;
  }

  // Counting must never interrupt the user, so failures are ignored.
  fetch("/api/v1/usage/place-actions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    keepalive: true,
    body: JSON.stringify({
      action,
      place_id: placeId,
    }),
  }).catch(() => {});
};

const initializeUsageCounts = () => {
  document.addEventListener("click", (event) => {
    const link = event.target.closest(
      "a[data-usage-action]"
    );

    if (!link?.href) {
      return;
    }

    recordPlaceAction(
      link.dataset.usageAction,
      link.dataset.placeId ||
        link.closest("[data-place-id]")?.dataset.placeId
    );
  });
};

const initializeSearchTextSharing = () => {
  const toggle = document.querySelector(
    "[data-search-text-sharing]"
  );

  toggle?.addEventListener("change", async () => {
    const enabled = toggle.checked;

    toggle.disabled = true;

    try {
      const response = await fetch(
        "/api/v1/usage/search-text-sharing",
        {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({ enabled }),
        }
      );

      if (!response.ok) {
        throw new Error("The setting was not saved.");
      }
    } catch (error) {
      console.warn(error);
      toggle.checked = !enabled;
    } finally {
      toggle.disabled = false;
    }
  });
};

const initializeSavedPlaces = () => {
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

    void toggleSavedPlace(placeId);
  });

  document
    .querySelector("[data-saved-places-more]")
    ?.addEventListener("click", () => {
      const showsEveryLoadedPlace =
        getVisibleSavedPlaceIds().every((placeId) =>
          savedPlaceDetails.has(placeId)
        );

      if (savedPlaceIds.size > 0 && showsEveryLoadedPlace) {
        visibleSavedPlaceCount += SAVED_PLACES_PAGE_SIZE;
      }

      void renderSavedPlacesView();
    });

  loadSavedPlaces().catch((error) => {
    console.warn(error);
  });
};

let selectedLocation =
  loadStoredLocation() || {
    ...DEFAULT_LOCATION,
  };

let PLACES = {};
let currentSearchPlaces = [];
let currentFilterStatus = null;
let currentSearchQuery = null;
let lastAppliedFilterSignature = "";

const activeResultFilters = new Set();

let activeDashboardView = "explore";
let discoveryCacheKey = null;
let discoveryMoodPreviews = new Map();
let discoverySections = [];
let discoveryRequestId = 0;
let latestSearchRequestId = 0;
let activeSearchSessionId = null;
let dashboardMap = null;
let mapsLibraryPromise = null;
let placeMapMarkers = new Map();
let selectedMapPlaceId = null;
let latestHeroPhotoRequestId = 0;
let placeTips = {};
let placeTipsState = "loading";
let latestTipsRequestId = 0;

const updateLocationLabels = () => {
  document
    .querySelectorAll(SELECTORS.locationLabel)
    .forEach((element) => {
      element.textContent = selectedLocation.label;
    });
};

const resetSearchComposer = () => {
  const input = document.querySelector(
    SELECTORS.searchInput
  );

  const submitButton = document.querySelector(
    SELECTORS.searchSubmit
  );

  if (input) {
    input.disabled = false;
    input.value = "";
  }

  if (submitButton) {
    submitButton.disabled = true;
  }
};

const setSelectedLocation = ({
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

  activeSearchSessionId = null;
  latestSearchRequestId += 1;
  resetSearchComposer();

  selectedLocation = {
    label: label.trim(),
    latitude,
    longitude,
  };

  saveSelectedLocation(selectedLocation);
  updateLocationLabels();
  updateDiscoveryLocation();

  discoveryCacheKey = null;
  discoveryMoodPreviews = new Map();
  discoverySections = [];
  discoveryRequestId += 1;

  if (activeDashboardView === "categories") {
    void renderDiscoveryHub({
      force: true,
    });
  }

  if (dashboardMap) {
    dashboardMap.setCenter({
      lat: latitude,
      lng: longitude,
    });

    dashboardMap.setZoom(13);
  }
};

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

  return "CityGuide could not access your current location.";
};

const hydrateDashboardIcons = () => {
  if (window.lucide) {
    window.lucide.createIcons();
  }
};

const loadGoogleMapsLibrary = () => {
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
        "__cityGuideGoogleMapsLoaded";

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
      "CityGuide map failed to load:",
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

const clearMapMarkers = () => {
  placeMapMarkers.forEach(({ marker }) => {
    marker.map = null;
  });

  placeMapMarkers.clear();
  selectedMapPlaceId = null;
};

const updateSelectedMapMarker = (placeId) => {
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
};

const formatMessageTime = (date = new Date()) =>
  new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);

const createMessageAvatar = (role) => {
  const avatar = document.createElement("div");

  avatar.className =
    `message-avatar message-avatar--${role}`;

  if (role === "user") {
    avatar.textContent = "SL";
    avatar.setAttribute(
      "aria-label",
      "Simon Lartey"
    );

    return avatar;
  }

  const logo = document.createElement("img");
  const markShell = document.createElement("span");

  logo.className = "message-avatar-logo";
  logo.src =
    "/static/images/instead-logo.svg";
  logo.alt = "";
  logo.setAttribute("aria-hidden", "true");

  markShell.className = "message-avatar-mark-shell";
  markShell.append(logo);

  avatar.append(markShell);
  avatar.setAttribute("aria-hidden", "true");

  return avatar;
};

const createConversationMessage = ({
  role,
  text,
  pending = false,
}) => {
  const row = document.createElement("div");

  row.className =
    `message-row message-row--${role}`;

  const bubble = document.createElement("article");

  bubble.className =
    `message-bubble message-bubble--${role}`;

  const message = document.createElement("p");
  message.textContent = text;

  // Add a visually hidden sender label for screen readers
  const sender = document.createElement("span");
  sender.className = "sr-only";
  sender.textContent = role === "user" ? "You:" : "Instead:";

  const time = document.createElement("time");
  const now = new Date();

  time.dateTime = now.toISOString();
  time.textContent = formatMessageTime(now);

  bubble.append(sender, message, time);

  if (pending) {
    bubble.dataset.pendingMessage = "";
    bubble.setAttribute("aria-busy", "true");
  }

  const avatar = createMessageAvatar(role);

  if (role === "user") {
    row.append(bubble, avatar);
  } else {
    row.append(avatar, bubble);
  }

  return {
    row,
    bubble,
    message,
  };
};

const scrollConversationToLatest = () => {
  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!conversation) {
    return;
  }

  conversation.lastElementChild?.scrollIntoView({
    behavior: "smooth",
    block: "nearest",
  });
};

const appendConversationMessage = ({
  role,
  text,
  pending = false,
}) => {
  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!conversation) {
    return null;
  }

  const renderedMessage = createConversationMessage({
    role,
    text,
    pending,
  });

  conversation.append(renderedMessage.row);
  scrollConversationToLatest();

  return renderedMessage;
};

const updateConversationMessage = (
  renderedMessage,
  text
) => {
  if (!renderedMessage) {
    return;
  }

  renderedMessage.message.textContent = text;
  renderedMessage.bubble.removeAttribute(
    "data-pending-message"
  );
  renderedMessage.bubble.setAttribute(
    "aria-busy",
    "false"
  );

  scrollConversationToLatest();
};

const buildSearchResultMessage = (
  query,
  resultCount
) => {
  const resultLabel =
    resultCount === 1 ? "place" : "places";

  return (
    `I found ${resultCount} ${resultLabel} matching ` +
    `“${query}” near ${selectedLocation.label}. ` +
    "Here are the local options I found."
  );
};

const formatPriceLevel = (priceLevel) => {
  const labels = {
    1: "Affordable",
    2: "Mid-Range",
    3: "Premium",
    4: "Luxury",
  };

  if (
    !Number.isInteger(priceLevel) ||
    !labels[priceLevel]
  ) {
    return "";
  }

  return labels[priceLevel];
};

const formatRating = (rating) => {
  if (typeof rating !== "number") {
    return "Not rated";
  }

  return String(rating);
};

const formatDistance = (distanceMiles) => {
  if (typeof distanceMiles !== "number") {
    return "Distance unavailable";
  }

  return `${distanceMiles} mi`;
};

const formatOpenStatus = (openNow) => {
  if (openNow === true) {
    return "Open now";
  }

  if (openNow === false) {
    return "Closed";
  }

  return "Hours unavailable";
};

const buildDirectionsUrl = (place) => {
  if (
    typeof place.maps_url === "string" &&
    place.maps_url.trim()
  ) {
    return place.maps_url;
  }

  if (
    typeof place.latitude === "number" &&
    typeof place.longitude === "number"
  ) {
    const destination =
      `${place.latitude},${place.longitude}`;

    return (
      "https://www.google.com/maps/dir/?" +
      new URLSearchParams({
        api: "1",
        destination,
      }).toString()
    );
  }

  return null;
};

const buildPhoneUrl = (phone) => {
  if (typeof phone !== "string" || !phone.trim()) {
    return null;
  }

  const normalizedPhone = phone.replace(
    /[^\d+]/g,
    ""
  );

  return normalizedPhone
    ? `tel:${normalizedPhone}`
    : null;
};

const buildWebsiteUrl = (website) => {
  if (typeof website !== "string" || !website.trim()) {
    return null;
  }

  try {
    const url = new URL(website);

    return ["http:", "https:"].includes(url.protocol)
      ? url.toString()
      : null;
  } catch {
    return null;
  }
};

const createPlaceAction = ({
  iconName,
  label,
  ariaLabel = label,
  url,
}) => {
  if (!url) {
    const button = document.createElement("button");

    button.type = "button";
    button.disabled = true;
    button.setAttribute(
      "aria-label",
      `${ariaLabel} unavailable`
    );

    const icon = document.createElement("span");
    icon.setAttribute("aria-hidden", "true");
    icon.setAttribute("data-lucide", iconName);

    button.append(
      icon,
      document.createTextNode(label)
    );

    return button;
  }

  const link = document.createElement("a");

  link.href = url;
  link.dataset.usageAction =
    PLACE_LINK_ACTIONS[iconName] || "";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  link.setAttribute(
    "aria-label",
    ariaLabel
  );

  if (url.startsWith("tel:")) {
    link.removeAttribute("target");
    link.removeAttribute("rel");
  }

  const icon = document.createElement("span");
  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("data-lucide", iconName);

  link.append(
    icon,
    document.createTextNode(label)
  );

  return link;
};

const updatePlaceAction = (
  element,
  {
    url,
    label,
    openInNewTab = true,
  }
) => {
  if (!element) {
    return;
  }

  element.setAttribute("aria-label", label);

  if (!url) {
    element.removeAttribute("href");
    element.removeAttribute("target");
    element.removeAttribute("rel");
    element.setAttribute("aria-disabled", "true");
    element.tabIndex = -1;
    return;
  }

  element.href = url;
  element.removeAttribute("aria-disabled");
  element.tabIndex = 0;

  if (openInNewTab) {
    element.target = "_blank";
    element.rel = "noopener noreferrer";
  } else {
    element.removeAttribute("target");
    element.removeAttribute("rel");
  }
};

const buildPlacePhotoUrl = (
  photo,
  width = 800
) => {
  const photoName = photo?.name;

  if (
    typeof photoName !== "string" ||
    photoName.trim().length === 0
  ) {
    return null;
  }

  const params = new URLSearchParams({
    name: photoName,
    width: String(width),
  });

  return `/api/v1/place-photo?${params.toString()}`;
};

const getPhotoAttributionNames = (photo) => {
  const attributions = photo?.author_attributions;

  if (!Array.isArray(attributions)) {
    return [];
  }

  return attributions
    .map((attribution) => attribution?.displayName)
    .filter(
      (name) =>
        typeof name === "string" &&
        name.trim().length > 0
    );
};

const getRecommendationImageClass = (index) => {
  const imageClasses = [
    "recommendation-image--one",
    "recommendation-image--two",
    "recommendation-image--three",
  ];

  return imageClasses[index % imageClasses.length];
};

const normalizePlaceForDashboard = (place, index) => ({
  ...place,
  rating: place.rating,
  ratingLabel: formatRating(place.rating),
  distance: formatDistance(place.distance_miles),
  price:
    formatPriceLevel(place.price_level) ||
    "Price unavailable",
  status: formatOpenStatus(place.open_now),
  hours: place.hours_text || "Hours unavailable",
  primaryPhoto:
    Array.isArray(place.photos) &&
    place.photos.length > 0
      ? place.photos[0]
      : null,
  photos: Array.isArray(place.photos) ? place.photos : [],
  heroClass: getRecommendationImageClass(index).replace(
    "recommendation-image",
    "place-hero"
  ),
  reasons: Array.isArray(place.match_reasons)
    ? place.match_reasons
    : [],
});

const updateCurrentPlaces = (places) => {
  const normalizedPlaces = places.map(
    normalizePlaceForDashboard
  );

  PLACES = Object.fromEntries(
    normalizedPlaces.map((place) => [
      place.id,
      place,
    ])
  );

  // These details are already loaded, so they need no lookup.
  normalizedPlaces.forEach((place) => {
    if (savedPlaceIds.has(place.id)) {
      savedPlaceDetails.set(place.id, place);
    }
  });

  return normalizedPlaces;
};

const createRecommendationCard = (place, index) => {
  const card = document.createElement("article");

  card.className = "recommendation-card";
  card.dataset.recommendationCard = "";
  card.dataset.placeId = place.id;
  card.tabIndex = 0;

  if (index === 0) {
    card.classList.add("recommendation-card--selected");
  }

  const image = document.createElement("div");
  image.className =
    `recommendation-image ${getRecommendationImageClass(index)}`;

  const photoUrl = buildPlacePhotoUrl(
    place.primaryPhoto,
    800
  );

  if (photoUrl) {
    const photo = document.createElement("img");
    const authorAttributions =
      place.primaryPhoto?.author_attributions;

    photo.className = "recommendation-photo";
    photo.src = photoUrl;
    photo.alt = `${place.name} location`;
    photo.loading = "lazy";
    photo.decoding = "async";

    if (
      Array.isArray(authorAttributions) &&
      authorAttributions.length > 0
    ) {
      const names = authorAttributions
        .map((attribution) => attribution?.displayName)
        .filter(Boolean);

      if (names.length > 0) {
        photo.dataset.photoAttribution =
          names.join(", ");
      }
    }

    photo.addEventListener("error", () => {
      photo.remove();

      image.classList.remove(
        "recommendation-image--has-photo"
      );
    });

    image.classList.add(
      "recommendation-image--has-photo"
    );
    image.append(photo);
  }

  const rank = document.createElement("span");
  rank.className = "recommendation-rank";
  rank.textContent = String(index + 1);

  const imageLabel = document.createElement("span");
  imageLabel.className = "recommendation-image-label";
  imageLabel.setAttribute("aria-hidden", "true");
  imageLabel.textContent = `${place.name} preview`;

  image.append(rank, imageLabel);

  const copy = document.createElement("div");
  copy.className = "recommendation-copy";

  const heading = document.createElement("div");
  heading.className = "recommendation-heading";

  const headingCopy = document.createElement("div");

  const name = document.createElement("h2");
  name.textContent = place.name;

  const meta = document.createElement("div");
  meta.className = "recommendation-meta";

  const rating = document.createElement("span");
  rating.className = "rating";
  if (typeof place.rating === "number") {
    const reviewCount =
      Number.isInteger(place.review_count)
        ? ` (${place.review_count})`
        : "";

    rating.textContent =
      `★ ${place.rating}${reviewCount}`;
  } else {
    rating.textContent = "Not rated";
  }

  const distance = document.createElement("span");
  distance.textContent = formatDistance(place.distance_miles);

  const price = document.createElement("span");
  price.textContent =
    formatPriceLevel(place.price_level) ||
    "Price unavailable";

  const availability = document.createElement("span");
  availability.className = "availability-pill";
  availability.textContent = formatOpenStatus(place.open_now);

  const separators = Array.from(
    { length: 3 },
    () => {
      const separator = document.createElement("span");
      separator.setAttribute("aria-hidden", "true");
      separator.textContent = "·";
      return separator;
    }
  );

  meta.append(
    rating,
    separators[0],
    distance,
    separators[1],
    price,
    separators[2],
    availability
  );

  headingCopy.append(name, meta);

  const saveButton = document.createElement("button");
  saveButton.type = "button";
  saveButton.className = "save-place-button";
  saveButton.dataset.placeId = place.id;
  saveButton.setAttribute(
    "aria-label",
    `Save ${place.name}`
  );
  saveButton.setAttribute(
    "aria-pressed",
    "false"
  );
  saveButton.setAttribute(
    "data-place-save-button",
    ""
  );

  const saveIcon = document.createElement("span");
  saveIcon.setAttribute("aria-hidden", "true");
  saveIcon.setAttribute("data-lucide", "heart");

  saveButton.append(saveIcon);
  heading.append(headingCopy, saveButton);

  const description = document.createElement("p");
  description.className = "recommendation-description";
  description.textContent = place.description;

  const tag = document.createElement("span");
  tag.className = "recommendation-tag";
  tag.textContent =
    place.tags?.[0] || place.category;

  const tipCount = document.createElement("span");
  tipCount.className =
    "recommendation-tag recommendation-tip-count";
  tipCount.dataset.tipCount = place.id;
  tipCount.hidden = true;

  copy.append(heading, description, tag, tipCount);

  const actions = document.createElement("div");
  actions.className = "recommendation-actions";

  actions.append(
    createPlaceAction({
      iconName: "navigation",
      label: "Directions",
      ariaLabel: `Get directions to ${place.name}`,
      url: buildDirectionsUrl(place),
    }),
    createPlaceAction({
      iconName: "phone",
      label: "Call",
      ariaLabel: `Call ${place.name}`,
      url: buildPhoneUrl(place.phone),
    }),
    createPlaceAction({
      iconName: "globe-2",
      label: "Website",
      ariaLabel: `Visit ${place.name} website`,
      url: buildWebsiteUrl(place.website),
    })
  );

  card.append(image, copy, actions);

  return card;
};

const createInspectorResult = (place, index) => {
  const result = document.createElement("button");

  result.type = "button";
  result.className = "inspector-result-item";
  result.dataset.placeResult = place.id;

  if (index === 0) {
    result.classList.add("inspector-result-item--active");
  }

  const rank = document.createElement("span");
  rank.className = "inspector-result-rank";
  rank.textContent = String(index + 1);

  const copy = document.createElement("span");
  copy.className = "inspector-result-copy";

  const name = document.createElement("span");
  name.className = "inspector-result-name";
  name.textContent = place.name;

  const meta = document.createElement("span");
  meta.className = "inspector-result-meta";
  meta.textContent = [
    formatRating(place.rating),
    formatDistance(place.distance_miles),
    formatPriceLevel(place.price_level) || "Price unavailable",
  ].join(" · ");

  copy.append(name, meta);
  result.append(rank, copy);

  return result;
};

const createSavedPlaceCard = (placeId) => {
  const place = savedPlaceDetails.get(placeId);
  const card = document.createElement("article");
  const heading = document.createElement("div");
  const name = document.createElement("h2");
  const description = document.createElement("p");
  const saveButton = document.createElement("button");
  const saveIcon = document.createElement("span");

  card.className = "saved-place-card";
  heading.className = "recommendation-heading";
  description.className = "recommendation-description";

  name.textContent = place?.name || "Place unavailable";
  description.textContent = place
    ? place.address
    : "The details of this place could not be loaded. " +
      "It may have closed or moved.";

  saveButton.type = "button";
  saveButton.className = "save-place-button";
  saveButton.dataset.placeId = placeId;
  saveButton.setAttribute("data-place-save-button", "");
  saveIcon.setAttribute("aria-hidden", "true");
  saveIcon.setAttribute("data-lucide", "heart");
  saveButton.append(saveIcon);

  heading.append(name, saveButton);
  card.append(heading, description);

  if (!place) {
    return card;
  }

  const tag = document.createElement("span");
  const actions = document.createElement("div");

  tag.className = "recommendation-tag";
  tag.textContent = place.permanently_closed
    ? "Permanently closed"
    : place.category;

  actions.className =
    "recommendation-actions saved-place-actions";
  actions.dataset.placeId = placeId;
  actions.append(
    createPlaceAction({
      iconName: "navigation",
      label: "Directions",
      ariaLabel: `Get directions to ${place.name}`,
      url: buildDirectionsUrl(place),
    })
  );

  card.append(tag, actions);

  return card;
};

const getVisibleSavedPlaceIds = () =>
  Array.from(savedPlaceIds).slice(0, visibleSavedPlaceCount);

const fetchSavedPlaceDetails = async () => {
  let placeIds;

  while (
    (placeIds = getVisibleSavedPlaceIds()
      .filter((placeId) => !savedPlaceDetails.has(placeId))
      .slice(0, SAVED_PLACES_PAGE_SIZE)).length > 0
  ) {
    const result = await requestSavedPlaces(
      "/details",
      placeIds
    );

    result.places.forEach((place) => {
      savedPlaceDetails.set(place.id, place);
    });
    result.unavailable.forEach((placeId) => {
      savedPlaceDetails.set(placeId, null);
    });

    // Places removed on another device are not returned.
    placeIds.forEach((placeId) => {
      if (!savedPlaceDetails.has(placeId)) {
        savedPlaceIds.delete(placeId);
      }
    });
  }
};

const loadSavedPlaceDetails = () => {
  // Every lookup is paid for, so only one request runs at a time.
  savedPlaceDetailsRequest ||=
    fetchSavedPlaceDetails().finally(() => {
      savedPlaceDetailsRequest = null;
    });

  return savedPlaceDetailsRequest;
};

const renderSavedPlacesView = async () => {
  const list = document.querySelector(
    SELECTORS.savedPlacesList
  );
  const emptyState = document.querySelector(
    SELECTORS.savedPlacesEmpty
  );
  const status = document.querySelector(
    "[data-saved-places-status]"
  );
  const moreButton = document.querySelector(
    "[data-saved-places-more]"
  );

  if (!list || !emptyState || !status || !moreButton) {
    return;
  }

  let failure = "";

  status.textContent = "Loading your saved places…";
  emptyState.hidden = true;
  moreButton.hidden = true;

  try {
    await loadSavedPlaces();
    await loadSavedPlaceDetails();
  } catch (error) {
    console.warn(error);
    failure = describeSavedPlacesError(
      "Some saved places could not be loaded.",
      error
    );
  }

  const placeIds = getVisibleSavedPlaceIds().filter(
    (placeId) => savedPlaceDetails.has(placeId)
  );

  list.replaceChildren(
    ...placeIds.map(createSavedPlaceCard)
  );
  list.hidden = placeIds.length === 0;
  emptyState.hidden =
    Boolean(failure) || savedPlaceIds.size > 0;
  status.textContent = failure;
  moreButton.textContent = failure
    ? "Try again"
    : "Show more";
  moreButton.hidden =
    !failure && savedPlaceIds.size <= visibleSavedPlaceCount;

  placeIds.forEach(updateSavedPlaceButtons);
  hydrateDashboardIcons();
};

const createDiscoveryIcon = (iconName) => {
  const icon = document.createElement("span");

  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("data-lucide", iconName);

  return icon;
};

const createDiscoveryMood = (mood) => {
  const button = document.createElement("button");

  button.type = "button";
  button.className =
    `discovery-mood discovery-mood--${mood.tone}`;
  button.dataset.discoveryQuery = mood.query;

  button.setAttribute(
    "aria-label",
    `${mood.title}: ${mood.description}`
  );

  const previewPlace =
    discoveryMoodPreviews.get(mood.id);

  const primaryPhoto = Array.isArray(
    previewPlace?.photos
  )
    ? previewPlace.photos[0]
    : null;

  const photoUrl = buildPlacePhotoUrl(
    primaryPhoto,
    800
  );

  if (photoUrl) {
    const image = document.createElement("img");

    image.className = "discovery-mood-photo";
    image.src = photoUrl;
    image.alt = "";
    image.loading = "lazy";
    image.decoding = "async";

    image.addEventListener("error", () => {
      image.remove();

      button.classList.remove(
        "discovery-mood--has-photo"
      );
    });

    button.classList.add(
      "discovery-mood--has-photo"
    );

    button.append(image);
  }

  const overlay = document.createElement("span");
  overlay.className = "discovery-mood-overlay";
  overlay.setAttribute("aria-hidden", "true");

  const iconShell = document.createElement("span");
  iconShell.className = "discovery-mood-icon";
  iconShell.setAttribute("aria-hidden", "true");

  iconShell.append(
    createDiscoveryIcon(mood.icon)
  );

  const title = document.createElement("strong");
  title.className = "discovery-mood-title";
  title.textContent = mood.title;

  button.append(
    overlay,
    iconShell,
    title
  );

  return button;
};

const createDiscoveryTile = (place) => {
  const button = document.createElement("button");

  button.type = "button";
  button.className = "discovery-tile";
  button.dataset.discoveryQuery =
    place.discovery_query ||
    `Tell me about ${place.name}`;

  button.setAttribute(
    "aria-label",
    `Explore ${place.name}`
  );

  const visual = document.createElement("span");
  visual.className = "discovery-tile-visual";

  const primaryPhoto = Array.isArray(place.photos)
    ? place.photos[0]
    : null;

  const photoUrl = buildPlacePhotoUrl(
    primaryPhoto,
    800
  );

  if (photoUrl) {
    const image = document.createElement("img");

    image.className = "discovery-tile-photo";
    image.src = photoUrl;
    image.alt = `${place.name} location`;
    image.loading = "lazy";
    image.decoding = "async";

    image.addEventListener("error", () => {
      image.remove();

      visual.classList.remove(
        "discovery-tile-visual--has-photo"
      );
    });

    visual.classList.add(
      "discovery-tile-visual--has-photo"
    );

    visual.append(image);

    const attributionNames =
      getPhotoAttributionNames(primaryPhoto);

    if (attributionNames.length > 0) {
      const attribution = document.createElement(
        "span"
      );

      attribution.className =
        "discovery-photo-attribution";

      attribution.textContent =
        `Photo: ${attributionNames.join(", ")}`;

      visual.append(attribution);
    }
  }

  const fallbackIcon =
    document.createElement("span");

  fallbackIcon.className =
    "discovery-tile-icon";

  fallbackIcon.append(
    createDiscoveryIcon("map-pin")
  );

  visual.append(fallbackIcon);

  const content = document.createElement("span");
  content.className = "discovery-tile-content";

  const title = document.createElement("strong");
  title.textContent = place.name;

  const metadata = document.createElement("span");

  metadata.textContent = [
    place.category,
    Number.isFinite(place.rating)
      ? `${place.rating} ★`
      : null,
    Number.isFinite(place.distance_miles)
      ? `${place.distance_miles.toFixed(1)} mi`
      : null,
  ]
    .filter(Boolean)
    .join(" · ");

  content.append(title, metadata);

  const arrow = createDiscoveryIcon(
    "arrow-up-right"
  );

  arrow.classList.add(
    "discovery-tile-arrow"
  );

  button.append(visual, content, arrow);

  return button;
};

const createDiscoveryCollection = (
  collection
) => {
  const section = document.createElement("section");

  section.className = "discovery-collection";
  section.setAttribute(
    "aria-labelledby",
    `discovery-${collection.id}-title`
  );

  const heading = document.createElement("header");
  heading.className = "discovery-section-heading";

  const headingCopy = document.createElement("div");

  const title = document.createElement("h2");
  title.id = `discovery-${collection.id}-title`;
  title.textContent = collection.title;

  const description = document.createElement("p");
  description.className =
    "discovery-section-description";
  description.textContent =
    collection.description || "";

  headingCopy.append(
    title,
    description
  );

  heading.append(headingCopy);

  const track = document.createElement("div");
  track.className = "discovery-track";

  track.replaceChildren(
    ...collection.places.map(
      createDiscoveryTile
    )
  );

  section.append(heading, track);

  return section;
};

const updateDiscoveryLocation = () => {
  const location = document.querySelector(
    SELECTORS.discoveryLocation
  );

  if (!location) {
    return;
  }

  const locationName =
    selectedLocation.label
      .split(",")[0]
      ?.trim() || "places nearby";

  location.textContent = locationName;
};

const setDiscoveryStatus = ({
  title,
  message,
  isError = false,
  hidden = false,
}) => {
  const status = document.querySelector(
    SELECTORS.discoveryStatus
  );

  const titleElement = document.querySelector(
    SELECTORS.discoveryStatusTitle
  );

  const messageElement = document.querySelector(
    SELECTORS.discoveryStatusMessage
  );

  if (
    !status ||
    !titleElement ||
    !messageElement
  ) {
    return;
  }

  titleElement.textContent = title;
  messageElement.textContent = message;

  status.classList.toggle(
    "discovery-loading-state--error",
    isError
  );

  status.hidden = hidden;
};

const fetchDiscoveryCollections = async ({
  signal,
} = {}) => {
  const response = await fetch(
    "/api/v1/discovery",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      signal,
      body: JSON.stringify({
        location: {
          latitude: selectedLocation.latitude,
          longitude: selectedLocation.longitude,
        },
      }),
    }
  );

  let data = {};

  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    throw new Error(
      data.error?.message ||
        "CityGuide could not load local collections."
    );
  }

  return data;
};

const renderDiscoveryHub = async ({
  force = false,
} = {}) => {
  const moodGrid = document.querySelector(
    SELECTORS.discoveryMoodGrid
  );

  const collections = document.querySelector(
    SELECTORS.discoveryCollections
  );

  if (!moodGrid || !collections) {
    return;
  }

  moodGrid.replaceChildren(
    ...DISCOVERY_MOODS.map(
      createDiscoveryMood
    )
  );

  updateDiscoveryLocation();
  hydrateDashboardIcons();

  const locationKey = [
    selectedLocation.latitude.toFixed(5),
    selectedLocation.longitude.toFixed(5),
  ].join(":");

  if (
    !force &&
    discoveryCacheKey === locationKey &&
    discoverySections.length > 0
  ) {
    collections.replaceChildren(
      ...discoverySections.map(
        createDiscoveryCollection
      )
    );

    collections.hidden = false;

    setDiscoveryStatus({
      title: "",
      message: "",
      hidden: true,
    });

    hydrateDashboardIcons();
    return;
  }

  const requestId = ++discoveryRequestId;

  collections.hidden = true;

  setDiscoveryStatus({
    title: "Finding places near you",
    message:
      "CityGuide is preparing local collections.",
  });

  try {
    const response =
      await fetchDiscoveryCollections();

    if (requestId !== discoveryRequestId) {
      return;
    }

    discoveryCacheKey = locationKey;

    discoveryMoodPreviews = new Map(
      Array.isArray(response.moods)
        ? response.moods
            .filter(
              (mood) =>
                typeof mood?.id === "string" &&
                mood.place
            )
            .map((mood) => [
              mood.id,
              mood.place,
            ])
        : []
    );

    discoverySections = Array.isArray(
      response.sections
    )
      ? response.sections.filter(
          (section) =>
            Array.isArray(section.places) &&
            section.places.length > 0
        )
      : [];

    if (discoverySections.length === 0) {
      setDiscoveryStatus({
        title: "No collections found",
        message:
          "Try another location or begin with one of the mood options above.",
      });

      return;
    }

    moodGrid.replaceChildren(
      ...DISCOVERY_MOODS.map(
        createDiscoveryMood
      )
    );

    collections.replaceChildren(
      ...discoverySections.map(
        createDiscoveryCollection
      )
    );

    collections.hidden = false;

    setDiscoveryStatus({
      title: "",
      message: "",
      hidden: true,
    });

    hydrateDashboardIcons();
  } catch (error) {
    if (requestId !== discoveryRequestId) {
      return;
    }

    console.error(
      "CityGuide discovery failed:",
      error
    );

    setDiscoveryStatus({
      title: "Local collections unavailable",
      message:
        error.message ||
        "Try again in a moment.",
      isError: true,
    });
  }
};

const launchDiscoverySearch = (query) => {
  const searchInput = document.querySelector(
    SELECTORS.searchInput
  );

  const searchForm = document.querySelector(
    SELECTORS.searchForm
  );

  if (!searchInput || !searchForm || !query) {
    return;
  }

  setDashboardView("explore");

  searchInput.value = query;

  searchInput.dispatchEvent(
    new Event("input", {
      bubbles: true,
    })
  );

  searchInput.focus();
  searchForm.requestSubmit();
};

const initializeDiscoveryHub = () => {
  const categoriesView = document.querySelector(
    '[data-dashboard-view="categories"]'
  );

  if (!categoriesView) {
    return;
  }

  categoriesView.addEventListener(
    "click",
    (event) => {
      const trigger = event.target.closest(
        SELECTORS.discoveryQuery
      );

      if (!trigger) {
        return;
      }

      launchDiscoverySearch(
        trigger.dataset.discoveryQuery
      );
    }
  );
};

const formatStudentDealCategory = (category) => {
  if (
    typeof category !== "string" ||
    category.length === 0
  ) {
    return "Other";
  }

  return category
    .replaceAll("-", " ")
    .replace(/\b\w/g, (character) =>
      character.toUpperCase()
    );
};

const formatStudentDealExpiration = (
  expiresAt
) => {
  if (!expiresAt) {
    return "No listed expiration";
  }

  const expirationDate = new Date(expiresAt);

  if (Number.isNaN(expirationDate.getTime())) {
    return "Expiration date unavailable";
  }

  return `Expires ${expirationDate.toLocaleDateString(
    undefined,
    {
      month: "short",
      day: "numeric",
      year: "numeric",
    }
  )}`;
};

const setStudentDealsState = ({
  title,
  message,
  hidden = false,
  isError = false,
  icon = "loader-circle",
}) => {
  const state = document.querySelector(
    SELECTORS.studentDealsState
  );

  const titleElement = document.querySelector(
    SELECTORS.studentDealsStateTitle
  );

  const messageElement = document.querySelector(
    SELECTORS.studentDealsStateMessage
  );

  if (!state || !titleElement || !messageElement) {
    return;
  }

  state.hidden = hidden;

  state.classList.toggle(
    "student-deals-state--error",
    isError
  );

  titleElement.textContent = title;
  messageElement.textContent = message;

  const iconElement = state.querySelector(
    "[data-lucide]"
  );

  if (iconElement) {
    iconElement.setAttribute(
      "data-lucide",
      icon
    );
  }

  hydrateDashboardIcons();
};

const createStudentDealMeta = ({
  icon,
  text,
}) => {
  const row = document.createElement("div");

  row.className = "student-deal-meta";

  const iconElement =
    document.createElement("span");

  iconElement.setAttribute(
    "aria-hidden",
    "true"
  );

  iconElement.setAttribute(
    "data-lucide",
    icon
  );

  const textElement =
    document.createElement("span");

  textElement.textContent = text;

  row.append(
    iconElement,
    textElement
  );

  return row;
};

const createExternalDealLink = ({
  url,
  label,
  className,
  icon = "external-link",
}) => {
  if (
    typeof url !== "string" ||
    !url.trim()
  ) {
    return null;
  }

  const link = document.createElement("a");

  link.className = className;
  link.href = url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";

  const iconElement =
    document.createElement("span");

  iconElement.setAttribute(
    "aria-hidden",
    "true"
  );

  iconElement.setAttribute(
    "data-lucide",
    icon
  );

  const labelElement =
    document.createElement("span");

  labelElement.textContent = label;

  link.append(
    iconElement,
    labelElement
  );

  return link;
};

const createStudentDealCard = (deal) => {
  const card = document.createElement("article");

  card.className = "student-deal-card";

  if (deal.is_featured) {
    card.classList.add(
      "student-deal-card--featured"
    );
  }

  const header = document.createElement("div");

  header.className = "student-deal-card-header";

  const category =
    document.createElement("span");

  category.className = "student-deal-category";
  category.textContent =
    formatStudentDealCategory(deal.category);

  header.append(category);

  if (deal.is_featured) {
    const featured =
      document.createElement("span");

    featured.className =
      "student-deal-featured-label";

    const featuredIcon =
      document.createElement("span");

    featuredIcon.setAttribute(
      "aria-hidden",
      "true"
    );

    featuredIcon.setAttribute(
      "data-lucide",
      "sparkles"
    );

    const featuredText =
      document.createElement("span");

    featuredText.textContent = "Featured";

    featured.append(
      featuredIcon,
      featuredText
    );

    header.append(featured);
  }

  const discount =
    document.createElement("div");

  discount.className =
    "student-deal-discount";

  discount.textContent =
    deal.discount_text || "Student offer";

  const title = document.createElement("h2");

  title.textContent =
    deal.title || "Student deal";

  const business =
    document.createElement("p");

  business.className =
    "student-deal-business";

  business.textContent =
    deal.business_name || "Local business";

  const description =
    document.createElement("p");

  description.className =
    "student-deal-description";

  description.textContent =
    deal.description ||
    "Student discount details are available from the business.";

  const footer = document.createElement("div");

  footer.className =
    "student-deal-card-footer";

  footer.append(
    createStudentDealMeta({
      icon: "map-pin",
      text:
        deal.location_name ||
        "Location unavailable",
    }),
    createStudentDealMeta({
      icon: "badge-check",
      text:
        deal.redemption_instructions ||
        "Show a valid student ID.",
    }),
    createStudentDealMeta({
      icon: "calendar-days",
      text: formatStudentDealExpiration(
        deal.expires_at
      ),
    })
  );

  if (deal.promo_code) {
    const code = document.createElement("div");

    code.className = "student-deal-code";

    const codeLabel =
      document.createElement("span");

    codeLabel.textContent = "Promo code";

    const codeValue =
      document.createElement("strong");

    codeValue.textContent = deal.promo_code;

    code.append(
      codeLabel,
      codeValue
    );

    footer.append(code);
  }

  const dealLink = createExternalDealLink({
    url: deal.deal_url,
    label: "View deal",
    className: "student-deal-link",
  });

  if (dealLink) {
    footer.append(dealLink);
  }

  card.append(
    header,
    discount,
    title,
    business,
    description,
    footer
  );

  return card;
};

const getFilteredStudentDeals = () => {
  const searchInput = document.querySelector(
    SELECTORS.studentDealsSearch
  );

  const searchTerm =
    searchInput?.value
      .trim()
      .toLowerCase() || "";

  return studentDeals.filter((deal) => {
    const matchesCategory =
      activeStudentDealFilter === "all" ||
      deal.category === activeStudentDealFilter;

    if (!matchesCategory) {
      return false;
    }

    if (!searchTerm) {
      return true;
    }

    const searchableText = [
      deal.business_name,
      deal.title,
      deal.description,
      deal.discount_text,
      deal.location_name,
      deal.category,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();

    return searchableText.includes(searchTerm);
  });
};

// The deals API returns only approved deals that are active now.
const renderPlaceDeals = () => {
  const section = document.querySelector("[data-place-deals]");

  if (!section) {
    return;
  }

  const place = getSelectedPlace();
  const deals = place
    ? studentDeals.filter((deal) => deal.place_id === place.id)
    : [];

  section
    .querySelector("[data-place-deals-list]")
    .replaceChildren(...deals.map(createStudentDealCard));
  section.hidden = deals.length === 0;
};

const renderStudentDeals = () => {
  renderPlaceDeals();

  const grid = document.querySelector(
    SELECTORS.studentDealsGrid
  );

  const count = document.querySelector(
    SELECTORS.studentDealsCount
  );

  if (!grid || !count) {
    return;
  }

  const filteredDeals =
    getFilteredStudentDeals();

  const dealLabel =
    filteredDeals.length === 1
      ? "deal"
      : "deals";

  count.textContent =
    `${filteredDeals.length} ${dealLabel}`;

  if (filteredDeals.length === 0) {
    grid.hidden = true;
    grid.replaceChildren();

    const hasFilters =
      activeStudentDealFilter !== "all" ||
      Boolean(
        document
          .querySelector(
            SELECTORS.studentDealsSearch
          )
          ?.value.trim()
      );

    setStudentDealsState({
      title: hasFilters
        ? "No matching deals"
        : "No student deals yet",
      message: hasFilters
        ? "Try a different search or category."
        : (
          "Approved local offers will appear here " +
          "as businesses submit them."
        ),
      icon: hasFilters
        ? "search-x"
        : "badge-percent",
    });

    return;
  }

  grid.replaceChildren(
    ...filteredDeals.map(
      createStudentDealCard
    )
  );

  grid.hidden = false;

  setStudentDealsState({
    title: "",
    message: "",
    hidden: true,
  });

  hydrateDashboardIcons();
};

const loadStudentDeals = async () => {
  if (studentDealsLoaded) {
    renderStudentDeals();
    return;
  }

  const grid = document.querySelector(
    SELECTORS.studentDealsGrid
  );

  if (!grid) {
    return;
  }

  grid.hidden = true;

  setStudentDealsState({
    title: "Loading student deals",
    message:
      "Checking for approved offers.",
    icon: "loader-circle",
  });

  try {
    const response = await fetch(
      STUDENT_DEALS_ENDPOINT,
      {
        headers: {
          Accept: "application/json",
        },
      }
    );

    if (!response.ok) {
      throw new Error(
        "Student deals could not be loaded."
      );
    }

    const data = await response.json();

    studentDeals = Array.isArray(data.deals)
      ? data.deals
      : [];

    studentDealsLoaded = true;

    renderStudentDeals();
  } catch (error) {
    console.error(
      "Instead student deals failed:",
      error
    );

    setStudentDealsState({
      title: "Student deals unavailable",
      message:
        "Please try opening this page again in a moment.",
      isError: true,
      icon: "circle-alert",
    });
  }
};

const setDealSubmissionFeedback = ({
  message = "",
  isError = false,
  hidden = false,
}) => {
  const feedback = document.querySelector(
    SELECTORS.dealSubmissionFeedback
  );

  if (!feedback) {
    return;
  }

  feedback.textContent = message;
  feedback.hidden = hidden;

  feedback.classList.toggle(
    "deal-submission-feedback--error",
    isError
  );
};

const openDealSubmission = () => {
  const overlay = document.querySelector(
    SELECTORS.dealSubmissionOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = false;

  document.body.classList.add(
    "deal-submission-open"
  );

  setDealSubmissionFeedback({
    hidden: true,
  });

  const firstField = overlay.querySelector(
    'input[name="business_name"]'
  );

  window.requestAnimationFrame(() => {
    firstField?.focus();
  });
};

const closeDealSubmission = () => {
  const overlay = document.querySelector(
    SELECTORS.dealSubmissionOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = true;

  document.body.classList.remove(
    "deal-submission-open"
  );

  document
    .querySelector(
      SELECTORS.openDealSubmission
    )
    ?.focus();
};

const serializeDealSubmission = (form) => {
  const formData = new FormData(form);

  const payload = {
    business_name:
      formData.get("business_name"),
    business_email:
      formData.get("business_email"),
    business_url:
      formData.get("business_url"),
    deal_url:
      formData.get("deal_url"),
    title: formData.get("title"),
    category: formData.get("category"),
    discount_text:
      formData.get("discount_text"),
    description:
      formData.get("description"),
    location_name:
      formData.get("location_name"),
    redemption_instructions:
      formData.get(
        "redemption_instructions"
      ),
    promo_code:
      formData.get("promo_code"),
    terms: formData.get("terms"),
  };

  const expirationValue =
    formData.get("expires_at");

  if (
    typeof expirationValue === "string" &&
    expirationValue.trim()
  ) {
    const expirationDate =
      new Date(expirationValue);

    if (
      !Number.isNaN(
        expirationDate.getTime()
      )
    ) {
      payload.expires_at =
        expirationDate.toISOString();
    }
  }

  return payload;
};

const setDealSubmissionLoading = (
  isLoading
) => {
  const submitButton = document.querySelector(
    SELECTORS.dealSubmissionSubmit
  );

  const submitLabel = document.querySelector(
    SELECTORS.dealSubmitLabel
  );

  if (submitButton) {
    submitButton.disabled = isLoading;
  }

  if (submitLabel) {
    submitLabel.textContent = isLoading
      ? "Submitting..."
      : "Submit for review";
  }
};

const submitStudentDeal = async (form) => {
  if (!form.reportValidity()) {
    return;
  }

  setDealSubmissionLoading(true);

  setDealSubmissionFeedback({
    message: "Submitting your deal...",
  });

  try {
    const response = await fetch(
      STUDENT_DEALS_ENDPOINT,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify(
          serializeDealSubmission(form)
        ),
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data?.error?.message ||
        "The deal could not be submitted."
      );
    }

    setDealSubmissionFeedback({
      message:
        data.message ||
        "Your deal was submitted for review.",
    });

    form.reset();

    window.setTimeout(() => {
      closeDealSubmission();
    }, 1600);
  } catch (error) {
    setDealSubmissionFeedback({
      message:
        error instanceof Error
          ? error.message
          : "The deal could not be submitted.",
      isError: true,
    });
  } finally {
    setDealSubmissionLoading(false);
  }
};

const initializeDealSubmission = () => {
  const overlay = document.querySelector(
    SELECTORS.dealSubmissionOverlay
  );

  const form = document.querySelector(
    SELECTORS.dealSubmissionForm
  );

  if (!overlay || !form) {
    return;
  }

  document
    .querySelector(
      SELECTORS.openDealSubmission
    )
    ?.addEventListener(
      "click",
      openDealSubmission
    );

  document
    .querySelectorAll(
      SELECTORS.closeDealSubmission
    )
    .forEach((button) => {
      button.addEventListener(
        "click",
        closeDealSubmission
      );
    });

  overlay.addEventListener(
    "click",
    (event) => {
      if (event.target === overlay) {
        closeDealSubmission();
      }
    }
  );

  document.addEventListener(
    "keydown",
    (event) => {
      if (
        event.key === "Escape" &&
        !overlay.hidden
      ) {
        closeDealSubmission();
      }
    }
  );

  form.addEventListener(
    "submit",
    (event) => {
      event.preventDefault();

      void submitStudentDeal(form);
    }
  );
};

const formatDealReviewDate = (value) => {
  if (!value) {
    return "Not provided";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return date.toLocaleString(
    undefined,
    {
      dateStyle: "medium",
      timeStyle: "short",
    }
  );
};

const setDealReviewCount = (count, kind = "deals") => {
  pendingReviewCounts[kind] = count;

  const total =
    pendingReviewCounts.deals + pendingReviewCounts.tips;
  const countElement = document.querySelector(
    SELECTORS.dealReviewCount
  );

  if (!countElement) {
    return;
  }

  countElement.textContent = String(total);
  countElement.hidden = total === 0;
};

const setDealReviewState = ({
  title,
  message,
  hidden = false,
  isError = false,
  icon = "loader-circle",
}) => {
  const state = document.querySelector(
    SELECTORS.dealReviewState
  );

  const titleElement = document.querySelector(
    SELECTORS.dealReviewStateTitle
  );

  const messageElement = document.querySelector(
    SELECTORS.dealReviewStateMessage
  );

  if (!state || !titleElement || !messageElement) {
    return;
  }

  state.hidden = hidden;

  state.classList.toggle(
    "deal-review-state--error",
    isError
  );

  titleElement.textContent = title;
  messageElement.textContent = message;

  const iconElement = state.querySelector(
    "[data-lucide]"
  );

  if (iconElement) {
    iconElement.setAttribute(
      "data-lucide",
      icon
    );
  }

  hydrateDashboardIcons();
};

const createDealReviewDetail = ({
  label,
  value,
  wide = false,
  url = null,
  linkLabel = "Open link",
}) => {
  const detail = document.createElement("div");

  detail.className = "deal-review-detail";

  if (wide) {
    detail.classList.add(
      "deal-review-detail--wide"
    );
  }

  const labelElement =
    document.createElement("span");

  labelElement.className =
    "deal-review-detail-label";

  labelElement.textContent = label;

  const valueElement =
    document.createElement("div");

  valueElement.className =
    "deal-review-detail-value";

  if (url) {
    const link = createExternalDealLink({
      url,
      label: linkLabel,
      className: "deal-review-link",
    });

    if (link) {
      valueElement.append(link);
    } else {
      valueElement.textContent =
        "Not provided";
    }
  } else {
    valueElement.textContent =
      value || "Not provided";
  }

  detail.append(
    labelElement,
    valueElement
  );

  return detail;
};

const moderateStudentDeal = async ({
  dealId,
  action,
  card,
  placeId = null,
}) => {
  card.classList.add(
    "deal-review-card--processing"
  );

  try {
    const response = await fetch(
      `${DEAL_MODERATION_ENDPOINT}/${dealId}/${action}`,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ place_id: placeId }),
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data?.error?.message ||
        "The deal could not be reviewed."
      );
    }

    card.remove();

    const list = document.querySelector(
      SELECTORS.dealReviewList
    );

    const remainingCount =
      list?.children.length || 0;

    setDealReviewCount(remainingCount);

    if (remainingCount === 0) {
      if (list) {
        list.hidden = true;
      }

      setDealReviewState({
        title: "No submissions awaiting review",
        message:
          "New business submissions will appear here.",
        icon: "clipboard-check",
      });
    }

    studentDealsLoaded = false;
    void loadStudentDeals();
  } catch (error) {
    card.classList.remove(
      "deal-review-card--processing"
    );

    window.alert(
      error instanceof Error
        ? error.message
        : "The deal could not be reviewed."
    );
  }
};

const getSelectedPlace = () =>
  PLACES[
    document.querySelector("[data-place-tips]")?.dataset
      .tipsPlaceId
  ] || null;

// Lets the reviewer attach the place that is open in Explore.
const createDealPlacePicker = () => {
  const detail = createDealReviewDetail({
    label: "Show on a place (optional)",
    value: "No place chosen",
    wide: true,
  });
  const value = detail.querySelector(
    ".deal-review-detail-value"
  );
  const button = document.createElement("button");

  button.type = "button";
  button.className = "deal-place-button";
  button.textContent = "Use selected place";
  detail.append(button);

  button.addEventListener("click", () => {
    if (detail.dataset.placeId) {
      delete detail.dataset.placeId;
      value.textContent = "No place chosen";
      button.textContent = "Use selected place";
      return;
    }

    const place = getSelectedPlace();

    if (!place) {
      value.textContent =
        "Search in Explore and open a place first.";
      return;
    }

    detail.dataset.placeId = place.id;
    value.textContent = [place.name, place.address]
      .filter(Boolean)
      .join(" · ");
    button.textContent = "Clear place";
  });

  return detail;
};

const createDealReviewCard = (deal) => {
  const card = document.createElement("article");

  card.className = "deal-review-card";

  const header = document.createElement("header");

  header.className =
    "deal-review-card-header";

  const heading =
    document.createElement("div");

  heading.className =
    "deal-review-card-heading";

  const title = document.createElement("h3");

  title.textContent =
    deal.title || "Untitled deal";

  const business =
    document.createElement("p");

  business.className =
    "deal-review-card-business";

  business.textContent = [
    deal.business_name,
    deal.business_email,
  ]
    .filter(Boolean)
    .join(" · ");

  heading.append(title, business);

  const discount =
    document.createElement("div");

  discount.className =
    "deal-review-discount";

  discount.textContent =
    deal.discount_text || "Student offer";

  header.append(heading, discount);

  const details =
    document.createElement("div");

  details.className = "deal-review-details";

  details.append(
    createDealReviewDetail({
      label: "Category",
      value: formatStudentDealCategory(
        deal.category
      ),
    }),
    createDealReviewDetail({
      label: "Location",
      value: deal.location_name,
    }),
    createDealReviewDetail({
      label: "Promo code",
      value: deal.promo_code,
    }),
    createDealReviewDetail({
      label: "Expiration",
      value: formatDealReviewDate(
        deal.expires_at
      ),
    }),
    createDealReviewDetail({
      label: "Business website or profile",
      url: deal.business_url,
      linkLabel: "Open business page",
      wide: true,
    }),
    createDealReviewDetail({
      label: "Deal or redemption page",
      url: deal.deal_url,
      linkLabel: "Open deal page",
      wide: true,
    }),
    createDealReviewDetail({
      label: "Description",
      value: deal.description,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Redemption instructions",
      value: deal.redemption_instructions,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Terms",
      value: deal.terms,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Submitted",
      value: formatDealReviewDate(
        deal.created_at
      ),
      wide: true,
    })
  );

  const placePicker = createDealPlacePicker();
  details.append(placePicker);

  const actions =
    document.createElement("footer");

  actions.className = "deal-review-actions";

  const rejectButton =
    document.createElement("button");

  rejectButton.type = "button";
  rejectButton.className =
    "deal-review-reject";

  rejectButton.innerHTML = `
    <span
      aria-hidden="true"
      data-lucide="x"
    ></span>
    Reject
  `;

  const approveButton =
    document.createElement("button");

  approveButton.type = "button";
  approveButton.className =
    "deal-review-approve";

  approveButton.innerHTML = `
    <span
      aria-hidden="true"
      data-lucide="check"
    ></span>
    Approve
  `;

  rejectButton.addEventListener(
    "click",
    () => {
      void moderateStudentDeal({
        dealId: deal.id,
        action: "reject",
        card,
      });
    }
  );

  approveButton.addEventListener(
    "click",
    () => {
      void moderateStudentDeal({
        dealId: deal.id,
        action: "approve",
        card,
        placeId: placePicker.dataset.placeId || null,
      });
    }
  );

  actions.append(
    rejectButton,
    approveButton
  );

  card.append(
    header,
    details,
    actions
  );

  return card;
};

const loadPendingDealReviews = async () => {
  const list = document.querySelector(
    SELECTORS.dealReviewList
  );

  if (!list) {
    return;
  }

  list.hidden = true;
  list.replaceChildren();

  setDealReviewState({
    title: "Loading submissions",
    message:
      "Checking for deals awaiting review.",
    icon: "loader-circle",
  });

  try {
    const response = await fetch(
      PENDING_DEALS_ENDPOINT,
      {
        headers: {
          Accept: "application/json",
        },
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data?.error?.message ||
        "Pending deals could not be loaded."
      );
    }

    const deals = Array.isArray(data.deals)
      ? data.deals
      : [];

    setDealReviewCount(deals.length);

    if (deals.length === 0) {
      setDealReviewState({
        title: "No submissions awaiting review",
        message:
          "New business submissions will appear here.",
        icon: "clipboard-check",
      });

      return;
    }

    list.replaceChildren(
      ...deals.map(createDealReviewCard)
    );

    list.hidden = false;

    setDealReviewState({
      title: "",
      message: "",
      hidden: true,
    });

    hydrateDashboardIcons();
  } catch (error) {
    setDealReviewState({
      title: "Review queue unavailable",
      message:
        error instanceof Error
          ? error.message
          : "Pending deals could not be loaded.",
      isError: true,
      icon: "circle-alert",
    });
  }
};

const showPendingTips = (cards) => {
  const list = document.querySelector("[data-tip-review-list]");

  list.replaceChildren(...cards);
  list.hidden = cards.length === 0;
  document.querySelector(
    "[data-tip-review-message]"
  ).textContent =
    cards.length === 0 ? "No tips awaiting review." : "";
  setDealReviewCount(cards.length, "tips");
};

const moderateTip = async (tipId, action, card) => {
  card.classList.add("deal-review-card--processing");

  try {
    const response = await fetch(
      `/api/v1/admin/tips/${tipId}/${action}`,
      { method: "POST" }
    );
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error?.message);
    }

    showPendingTips(
      [...card.parentElement.children].filter(
        (other) => other !== card
      )
    );
  } catch (error) {
    card.classList.remove("deal-review-card--processing");
    window.alert(
      error.message || "The tip could not be reviewed."
    );
  }
};

const createTipReviewCard = (tip) => {
  const card = document.createElement("article");
  card.className = "deal-review-card";

  const details = document.createElement("div");
  details.className = "deal-review-details";

  // The writer sends the place name, so the link shows which place
  // the tip is really about.
  const placeUrl = new URL(
    "https://www.google.com/maps/search/?api=1"
  );
  placeUrl.searchParams.set("query", tip.place_name);
  placeUrl.searchParams.set("query_place_id", tip.place_id);

  details.append(
    createDealReviewDetail({
      label: "Tip",
      value: tip.text,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Place name sent with the tip",
      value: tip.place_name,
    }),
    createDealReviewDetail({
      label: "Check the place",
      url: placeUrl.href,
      linkLabel: "Open in Google Maps",
    }),
    createDealReviewDetail({
      label: "Submitted",
      value: formatDealReviewDate(tip.created_at),
      wide: true,
    })
  );

  const actions = document.createElement("footer");
  actions.className = "deal-review-actions";

  [
    ["Reject", "reject"],
    ["Approve", "approve"],
  ].forEach(([label, action]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `deal-review-${action}`;
    button.textContent = label;
    button.addEventListener("click", () => {
      void moderateTip(tip.id, action, card);
    });
    actions.append(button);
  });

  card.append(details, actions);

  return card;
};

const loadPendingTips = async () => {
  const message = document.querySelector(
    "[data-tip-review-message]"
  );

  message.textContent = "Loading tips…";

  try {
    const response = await fetch("/api/v1/admin/tips/pending");

    if (!response.ok) {
      throw new Error("Pending tips could not be loaded.");
    }

    const data = await response.json();

    showPendingTips(data.tips.map(createTipReviewCard));
    hydrateDashboardIcons();
  } catch (error) {
    console.warn(error);
    message.textContent = "Pending tips could not be loaded.";
  }
};

const openDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = false;

  document.body.classList.add(
    "deal-submission-open"
  );

  void loadPendingDealReviews();
  void loadPendingTips();
};

const closeDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = true;

  document.body.classList.remove(
    "deal-submission-open"
  );

  document
    .querySelector(
      SELECTORS.openDealReview
    )
    ?.focus();
};

const initializeDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  document
    .querySelector(
      SELECTORS.openDealReview
    )
    ?.addEventListener(
      "click",
      openDealReview
    );

  document
    .querySelector(
      SELECTORS.closeDealReview
    )
    ?.addEventListener(
      "click",
      closeDealReview
    );

  overlay.addEventListener(
    "click",
    (event) => {
      if (event.target === overlay) {
        closeDealReview();
      }
    }
  );

  document.addEventListener(
    "keydown",
    (event) => {
      if (
        event.key === "Escape" &&
        !overlay.hidden
      ) {
        closeDealReview();
      }
    }
  );

  void loadPendingDealReviews();
  void loadPendingTips();
};

const initializeStudentDeals = () => {
  const dealsView = document.querySelector(
    SELECTORS.studentDealsView
  );

  if (!dealsView) {
    return;
  }

  document
    .querySelector(
      SELECTORS.studentDealsSearch
    )
    ?.addEventListener(
      "input",
      renderStudentDeals
    );

  document
    .querySelectorAll(
      SELECTORS.studentDealFilter
    )
    .forEach((filterButton) => {
      filterButton.addEventListener(
        "click",
        () => {
          activeStudentDealFilter =
            filterButton.dataset
              .studentDealFilter || "all";

          document
            .querySelectorAll(
              SELECTORS.studentDealFilter
            )
            .forEach((button) => {
              const isActive =
                button === filterButton;

              button.classList.toggle(
                "student-deal-filter--active",
                isActive
              );

              button.setAttribute(
                "aria-pressed",
                String(isActive)
              );
            });

          renderStudentDeals();
        }
      );
    });
};

const setDashboardView = (viewName) => {
  const supportedViews = new Set([
    "explore",
    "saved",
    "categories",
    "deals",
  ]);

  activeDashboardView = supportedViews.has(viewName)
    ? viewName
    : "explore";

  const isContentView =
    activeDashboardView !== "explore";

  document
    .querySelectorAll(SELECTORS.dashboardView)
    .forEach((view) => {
      view.hidden =
        view.dataset.dashboardView !==
        activeDashboardView;
    });

  document
    .querySelectorAll(
      SELECTORS.dashboardNavigation
    )
    .forEach((link) => {
      const isActive =
        link.dataset.dashboardNavigation ===
        activeDashboardView;

      link.classList.toggle(
        "sidebar-link--active",
        isActive
      );

      if (isActive) {
        link.setAttribute(
          "aria-current",
          "page"
        );
      } else {
        link.removeAttribute("aria-current");
      }
    });

  document
    .querySelector(SELECTORS.sidebarShell)
    ?.classList.toggle(
      "dashboard-shell--saved-view",
      isContentView
    );

  if (activeDashboardView === "saved") {
    void renderSavedPlacesView();
  }

  if (activeDashboardView === "categories") {
    void renderDiscoveryHub();
  }

  if (activeDashboardView === "deals") {
    void loadStudentDeals();
  }

  hydrateDashboardIcons();
};

const initializeDashboardNavigation = () => {
  document
    .querySelectorAll(
      SELECTORS.dashboardNavigation
    )
    .forEach((link) => {
      link.addEventListener(
        "click",
        (event) => {
          event.preventDefault();

          setDashboardView(
            link.dataset.dashboardNavigation
          );
        }
      );
    });

  document
    .querySelector(
      SELECTORS.savedPlacesExplore
    )
    ?.addEventListener("click", () => {
      setDashboardView("explore");

      document
        .querySelector(SELECTORS.searchInput)
        ?.focus();
    });
};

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

const renderMapMarkers = async (places) => {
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

const buildActiveSearchFilters = () => {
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

const buildFilterSignature = (filters) =>
  JSON.stringify(filters);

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
    const priceLevel = Number(place.price_level);

    if (
      !Number.isFinite(priceLevel) ||
      !selectedPriceLevels.has(priceLevel)
    ) {
      return false;
    }
  }

  if (
    activeResultFilters.has("open") &&
    place.open_now !== true
  ) {
    return false;
  }

  if (activeResultFilters.has("rated")) {
    const rating = Number(place.rating);

    if (
      !Number.isFinite(rating) ||
      rating < FILTER_SETTINGS.rated.minimumRating
    ) {
      return false;
    }
  }

  if (activeResultFilters.has("nearby")) {
    const distance = Number(place.distance_miles);

    if (
      !Number.isFinite(distance) ||
      distance >
        FILTER_SETTINGS.nearby.maximumDistanceMiles
    ) {
      return false;
    }
  }

  return true;
};

const getFilteredSearchPlaces = () =>
  currentSearchPlaces.filter(
    placeMatchesActiveFilters
  );

const normalizeFilterStatus = (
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
    currentSearchPlaces.length === 0 ||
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

const renderFilteredSearchResults = () => {
  if (
    currentFilterStatus?.mode === "fallback"
  ) {
    applySearchResults(currentSearchPlaces);

    showResultsState({
      title:
        currentFilterStatus.title ||
        "Showing relevant alternatives",
      message:
        currentFilterStatus.message ||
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

const resetResultFilters = () => {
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

const syncResultFilters = (filters) => {
  resetResultFilters();

  if (
    !filters ||
    typeof filters !== "object" ||
    Array.isArray(filters)
  ) {
    lastAppliedFilterSignature = "";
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

  lastAppliedFilterSignature =
    buildFilterSignature(filters);
};

const refreshSearchWithActiveFilters = async () => {
  if (
    typeof currentSearchQuery !== "string" ||
    !currentSearchQuery.trim()
  ) {
    renderFilteredSearchResults();
    return;
  }

  const activeFilters = buildActiveSearchFilters();
  const filterSignature = buildFilterSignature(
    activeFilters
  );

  if (filterSignature === lastAppliedFilterSignature) {
    return;
  }

  const status = document.querySelector(
    SELECTORS.searchStatus
  );

  const requestId = ++latestSearchRequestId;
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
      currentSearchQuery,
      {
        signal: controller.signal,
        filters: activeFilters,
      }
    );

    if (requestId !== latestSearchRequestId) {
      return;
    }

    lastAppliedFilterSignature = filterSignature;

    activeSearchSessionId =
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

    currentSearchPlaces = Array.isArray(
      searchResponse.results
    )
      ? [...searchResponse.results]
      : [];

    currentFilterStatus =
      normalizeFilterStatus(
        searchResponse.filter_status
      );

    if (currentSearchPlaces.length === 0) {
      applySearchResults([]);

      showResultsState({
        title:
          currentFilterStatus?.title ||
          (
            activeResultFilters.size > 0
              ? "No places match these filters"
              : "No matching places found"
          ),
        message:
          currentFilterStatus?.message ||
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
    if (requestId !== latestSearchRequestId) {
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

const initializeFilterChips = () => {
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

const createPlaceGalleryThumbnail = (
  place,
  photo,
  index
) => {
  const thumbnail = document.createElement("button");

  thumbnail.type = "button";
  thumbnail.className = "place-gallery-thumbnail";
  thumbnail.setAttribute(
    "aria-label",
    `View photo ${index + 1} of ${place.name}`
  );

  const photoUrl = buildPlacePhotoUrl(photo, 400);

  if (!photoUrl) {
    thumbnail.disabled = true;
    return thumbnail;
  }

  const image = document.createElement("img");

  image.src = photoUrl;
  image.alt = "";
  image.loading = "lazy";
  image.decoding = "async";

  image.addEventListener("error", () => {
    const wasActive = thumbnail.classList.contains(
      "place-gallery-thumbnail--active"
    );

    thumbnail.remove();

    if (wasActive) {
      const nextThumbnail = document.querySelector(
        ".place-gallery-thumbnail"
      );

      nextThumbnail?.click();
    }
  });

  thumbnail.append(image);

  thumbnail.addEventListener("click", () => {
    updateSelectedPlacePhoto(
      place,
      photo,
      index
    );
  });

  return thumbnail;
};

const updateSelectedPlacePhoto = (
  place,
  photo,
  activeIndex = 0
) => {
  const requestId = ++latestHeroPhotoRequestId;
  const hero = document.querySelector(
    SELECTORS.placeHero
  );
  const heroPhoto = hero?.querySelector(
    "[data-place-hero-photo]"
  );
  const attribution = document.querySelector(
    SELECTORS.placePhotoAttribution
  );
  const gallery = document.querySelector(
    SELECTORS.placeGallery
  );

  if (!hero || !heroPhoto || !attribution) {
    return;
  }

  const photoUrl = buildPlacePhotoUrl(photo, 1600);

  gallery
    ?.querySelectorAll(".place-gallery-thumbnail")
    .forEach((thumbnail, index) => {
      thumbnail.classList.toggle(
        "place-gallery-thumbnail--active",
        index === activeIndex
      );
    });

  if (!photoUrl) {
    if (requestId !== latestHeroPhotoRequestId) {
      return;
    }

    heroPhoto.hidden = true;
    heroPhoto.removeAttribute("src");
    heroPhoto.alt = "";
    hero.classList.remove("place-hero--has-photo");
    attribution.hidden = true;
    attribution.textContent = "";
    return;
  }

  heroPhoto.hidden = true;
  heroPhoto.alt = `${place.name} location`;
  heroPhoto.src = photoUrl;

  const attributionNames =
    getPhotoAttributionNames(photo);

  if (attributionNames.length > 0) {
    attribution.textContent =
      `Photo: ${attributionNames.join(", ")}`;
    attribution.hidden = false;
  } else {
    attribution.textContent = "";
    attribution.hidden = true;
  }

  heroPhoto.onload = () => {
    if (requestId !== latestHeroPhotoRequestId) {
      return;
    }

    heroPhoto.hidden = false;
    hero.classList.add("place-hero--has-photo");
  };

  heroPhoto.onerror = () => {
    if (requestId !== latestHeroPhotoRequestId) {
      return;
    }

    heroPhoto.hidden = true;
    heroPhoto.removeAttribute("src");
    heroPhoto.alt = "";
    hero.classList.remove("place-hero--has-photo");
    attribution.hidden = true;
    attribution.textContent = "";
  };
};

const renderSelectedPlacePhotos = (place) => {
  const gallery = document.querySelector(
    SELECTORS.placeGallery
  );

  if (!gallery) {
    return;
  }

  const photos = place.photos
    .filter(
      (photo) =>
        typeof photo?.name === "string" &&
        photo.name.trim().length > 0
    )
    .slice(0, 5);

  gallery.replaceChildren(
    ...photos.map((photo, index) =>
      createPlaceGalleryThumbnail(
        place,
        photo,
        index
      )
    )
  );

  gallery.hidden = photos.length === 0;

  updateSelectedPlacePhoto(
    place,
    photos[0] || null,
    0
  );
};

const renderTipCounts = () => {
  document
    .querySelectorAll("[data-tip-count]")
    .forEach((badge) => {
      const count =
        placeTips[badge.dataset.tipCount]?.length || 0;

      badge.hidden = count === 0;
      badge.textContent =
        count === 1 ? "1 student tip" : `${count} student tips`;
    });
};

const renderPlaceTips = () => {
  const section = document.querySelector("[data-place-tips]");

  if (!section || section.hidden) {
    return;
  }

  const tips = placeTips[section.dataset.tipsPlaceId] || [];
  const message = section.querySelector(
    "[data-place-tips-message]"
  );

  message.textContent = {
    loading: "Loading tips…",
    failed: "Tips are unavailable right now.",
    ready: "No tips yet.",
  }[placeTipsState];
  message.hidden = tips.length > 0;

  section
    .querySelector("[data-place-tips-list]")
    .replaceChildren(
      ...tips.map((tip) => {
        const item = document.createElement("li");
        item.textContent = tip.text;

        if ("canRemoveTips" in section.dataset) {
          item.append(createTipRemoveButton(tip));
        }

        return item;
      })
    );
};

const createTipRemoveButton = (tip) => {
  const button = document.createElement("button");

  button.type = "button";
  button.className = "place-tip-remove";
  button.textContent = "Remove";
  button.setAttribute("aria-label", `Remove tip: ${tip.text}`);
  button.addEventListener("click", () => {
    void removeApprovedTip(tip, button);
  });

  return button;
};

const removeApprovedTip = async (tip, button) => {
  if (
    !window.confirm(
      "Remove this tip? Students will no longer see it, " +
      "and it cannot be put back here."
    )
  ) {
    return;
  }

  const status = document.querySelector(
    "[data-tip-removal-status]"
  );
  let message = "The tip was removed.";

  button.disabled = true;

  try {
    const response = await fetch(
      `/api/v1/admin/tips/${tip.id}/remove`,
      { method: "POST" }
    );

    if (!response.ok) {
      throw new Error("The tip was not removed.");
    }

    Object.keys(placeTips).forEach((placeId) => {
      placeTips[placeId] = placeTips[placeId].filter(
        (other) => other.id !== tip.id
      );
    });
    renderTipCounts();
    renderPlaceTips();
  } catch (error) {
    console.warn(error);
    message = "The tip could not be removed. Please try again.";
    button.disabled = false;
  }

  status.textContent = message;
};

const showPlaceTips = (placeId) => {
  const section = document.querySelector("[data-place-tips]");

  if (!section) {
    return;
  }

  // A draft belongs to one place, so it is cleared when that changes.
  if (section.dataset.tipsPlaceId !== (placeId || "")) {
    section.dataset.tipsPlaceId = placeId || "";
    resetPlaceTipForm();

    const status = section.querySelector(
      "[data-tip-removal-status]"
    );

    if (status) {
      status.textContent = "";
    }
  }

  section.hidden = !placeId;
  renderPlaceTips();
  renderPlaceDeals();
};

const loadPlaceTips = async (places) => {
  latestTipsRequestId += 1;

  const requestId = latestTipsRequestId;
  const placeIds = places
    .slice(0, 20)
    .map((place) => place.id);

  placeTips = {};
  placeTipsState = "loading";

  if (placeIds.length === 0) {
    return;
  }

  let tips = {};
  let state = "failed";

  // Search results stay usable when tips cannot be loaded.
  try {
    const response = await fetch("/api/v1/tips/lookup", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ place_ids: placeIds }),
    });

    if (response.ok) {
      tips = (await response.json()).tips;
      state = "ready";
    }
  } catch (error) {
    console.warn("Tips could not be loaded.", error);
  }

  if (requestId !== latestTipsRequestId) {
    return;
  }

  placeTips = tips;
  placeTipsState = state;
  renderTipCounts();
  renderPlaceTips();
};

const updateTipCharacterCount = (form) => {
  form.querySelector("[data-place-tip-count]").textContent =
    `${form.elements.text.value.length}/280`;
};

const resetPlaceTipForm = () => {
  const form = document.querySelector("[data-place-tip-form]");

  if (!form) {
    return;
  }

  form.reset();
  form.querySelector("[data-place-tip-status]").textContent = "";
  updateTipCharacterCount(form);
};

const submitPlaceTip = async (form) => {
  const section = form.closest("[data-place-tips]");
  const button = form.querySelector("button");
  const place = PLACES[section.dataset.tipsPlaceId];

  if (!place || button.disabled) {
    return;
  }

  let message = "Your tip could not be sent. Please try again.";
  let sent = false;

  button.disabled = true;

  try {
    const response = await fetch("/api/v1/tips", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        place_id: place.id,
        place_name: String(place.name).slice(0, 200),
        text: form.elements.text.value,
      }),
    });
    const data = await response.json();

    sent = response.ok;
    message = data.message || data.error?.message || message;
  } catch (error) {
    console.warn("The tip could not be sent.", error);
  } finally {
    button.disabled = false;
  }

  // The person may have opened another place in the meantime.
  if (section.dataset.tipsPlaceId !== place.id) {
    return;
  }

  if (sent) {
    resetPlaceTipForm();
  }

  form.querySelector("[data-place-tip-status]").textContent =
    message;
};

const initializePlaceTipForm = () => {
  const form = document.querySelector("[data-place-tip-form]");

  form?.addEventListener("input", () => {
    updateTipCharacterCount(form);
  });

  form?.addEventListener("submit", (event) => {
    event.preventDefault();
    void submitPlaceTip(form);
  });
};

const updatePlaceDetails = (placeId) => {
  const place = PLACES[placeId];

  if (!place) {
    return;
  }

  document.querySelector("[data-place-name]").textContent =
    place.name;

  const ratingLabel =
    typeof place.rating === "number"
      ? Number.isInteger(place.review_count)
        ? `${place.rating} (${place.review_count} reviews)`
        : String(place.rating)
      : "Not rated";
  const distanceLabel =
    place.distance ||
    formatDistance(place.distance_miles);
  const priceLabel =
    place.price ||
    formatPriceLevel(place.price_level) ||
    "Price unavailable";
  const statusLabel =
    place.status ||
    formatOpenStatus(place.open_now);

  document
    .querySelectorAll(
      ".place-details-card [data-place-save-button]"
    )
    .forEach((button) => {
      button.dataset.placeId = place.id;
      button.disabled = false;
    });

  updateSavedPlaceButtons(place.id);

  document.querySelector("[data-place-rating]").textContent =
    ratingLabel;
  document.querySelector("[data-place-distance]").textContent =
    distanceLabel;
  document.querySelector("[data-place-price]").textContent =
    priceLabel;
  document.querySelector("[data-place-status]").textContent =
    statusLabel;
  document.querySelector("[data-place-address]").textContent =
    place.address || "Address unavailable";
  document.querySelector("[data-place-hours]").textContent =
    place.hours || "Hours unavailable";

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeDirectionsAction
    ),
    {
      url: buildDirectionsUrl(place),
      label: `Get directions to ${place.name}`,
    }
  );

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeCallAction
    ),
    {
      url: buildPhoneUrl(place.phone),
      label: `Call ${place.name}`,
      openInNewTab: false,
    }
  );

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeWebsiteAction
    ),
    {
      url: buildWebsiteUrl(place.website),
      label: `Visit ${place.name} website`,
    }
  );

  [
    [SELECTORS.placeDirectionsAction, "directions"],
    [SELECTORS.placeCallAction, "call"],
    [SELECTORS.placeWebsiteAction, "website"],
  ].forEach(([selector, action]) => {
    const link = document.querySelector(selector);

    if (link) {
      link.dataset.usageAction = action;
      link.dataset.placeId = place.id;
    }
  });

  const hero = document.querySelector(
    SELECTORS.placeHero
  );

  if (hero) {
    hero.classList.remove(
      "place-hero--one",
      "place-hero--two",
      "place-hero--three"
    );
    hero.classList.add(place.heroClass);
  }

  renderSelectedPlacePhotos(place);

  const reasons = document.querySelector("[data-place-reasons]");

  reasons.replaceChildren(
    ...(place.reasons || []).map((reason) => {
      const listItem = document.createElement("li");
      const icon = document.createElement("span");
      const text = document.createTextNode(reason);

      icon.setAttribute("aria-hidden", "true");
      icon.setAttribute("data-lucide", "check");

      listItem.append(icon, text);

      return listItem;
    })
  );

  showPlaceTips(place.id);
  hydrateDashboardIcons();
};

const clearSelectedPlaceDetails = () => {
  latestHeroPhotoRequestId += 1;
  showPlaceTips(null);

  const name = document.querySelector("[data-place-name]");
  const rating = document.querySelector("[data-place-rating]");
  const distance = document.querySelector("[data-place-distance]");
  const price = document.querySelector("[data-place-price]");
  const status = document.querySelector("[data-place-status]");
  const address = document.querySelector("[data-place-address]");
  const hours = document.querySelector("[data-place-hours]");
  const reasons = document.querySelector("[data-place-reasons]");
  const hero = document.querySelector(
    SELECTORS.placeHero
  );
  const heroPhoto = hero?.querySelector(
    "[data-place-hero-photo]"
  );
  const gallery = document.querySelector(
    SELECTORS.placeGallery
  );
  const attribution = document.querySelector(
    SELECTORS.placePhotoAttribution
  );

  if (name) {
    name.textContent = "No place selected";
  }

  if (rating) {
    rating.textContent = "Rating unavailable";
  }

  if (distance) {
    distance.textContent = "Distance unavailable";
  }

  if (price) {
    price.textContent = "Price unavailable";
  }

  if (status) {
    status.textContent = "Unavailable";
  }

  if (address) {
    address.textContent = "Address unavailable";
  }

  if (hours) {
    hours.textContent = "Hours unavailable";
  }

  if (reasons) {
    reasons.replaceChildren();
  }

  document
    .querySelectorAll(
      ".place-details-card [data-place-save-button]"
    )
    .forEach((button) => {
      delete button.dataset.placeId;
      button.disabled = true;
      button.classList.remove(
        "place-save-control--saved"
      );
      button.setAttribute(
        "aria-pressed",
        "false"
      );
      button.setAttribute(
        "aria-label",
        "Save selected place"
      );

      const label = button.querySelector(
        "[data-place-save-label]"
      );

      if (label) {
        label.textContent = "Save";
      }
    });

  if (hero && heroPhoto) {
    hero.classList.remove("place-hero--has-photo");
    heroPhoto.hidden = true;
    heroPhoto.removeAttribute("src");
    heroPhoto.alt = "";
  }

  if (gallery) {
    gallery.replaceChildren();
    gallery.hidden = true;
  }

  if (attribution) {
    attribution.textContent = "";
    attribution.hidden = true;
  }

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeDirectionsAction
    ),
    {
      url: null,
      label: "Directions unavailable",
    }
  );

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeCallAction
    ),
    {
      url: null,
      label: "Phone number unavailable",
      openInNewTab: false,
    }
  );

  updatePlaceAction(
    document.querySelector(
      SELECTORS.placeWebsiteAction
    ),
    {
      url: null,
      label: "Website unavailable",
    }
  );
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

  const selectedMarker =
    placeMapMarkers.get(placeId);

  if (selectedMarker && dashboardMap) {
    dashboardMap.panTo(
      selectedMarker.position
    );
  }

  updatePlaceDetails(placeId);
};

// The app selects the first result by itself, so only a person's own
// choice is counted as opening a place.
const openPlace = (placeId) => {
  recordPlaceAction("place_open", placeId);
  selectPlace(placeId);
};

const initializeRecommendationCards = () => {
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

const activateInspectorTab = (tabName) => {
  document
    .querySelectorAll(SELECTORS.inspectorTab)
    .forEach((tab) => {
      const isActive = tab.dataset.inspectorTab === tabName;

      tab.classList.toggle("inspector-tab--active", isActive);
      tab.setAttribute("aria-selected", String(isActive));
      tab.tabIndex = isActive ? 0 : -1;
    });

  document
    .querySelectorAll(SELECTORS.inspectorPanel)
    .forEach((panel) => {
      panel.hidden = panel.dataset.inspectorPanel !== tabName;
    });
};

const initializeInspectorTabs = () => {
  const tabs = Array.from(
    document.querySelectorAll(
      SELECTORS.inspectorTab
    )
  );

  tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => {
      activateInspectorTab(
        tab.dataset.inspectorTab
      );
    });

    tab.addEventListener("keydown", (event) => {
      if (
        event.key !== "ArrowLeft" &&
        event.key !== "ArrowRight" &&
        event.key !== "Home" &&
        event.key !== "End"
      ) {
        return;
      }

      event.preventDefault();

      let nextIndex = index;

      if (event.key === "ArrowRight") {
        nextIndex = (index + 1) % tabs.length;
      }

      if (event.key === "ArrowLeft") {
        nextIndex =
          (index - 1 + tabs.length) %
          tabs.length;
      }

      if (event.key === "Home") {
        nextIndex = 0;
      }

      if (event.key === "End") {
        nextIndex = tabs.length - 1;
      }

      const nextTab = tabs[nextIndex];

      activateInspectorTab(
        nextTab.dataset.inspectorTab
      );
      nextTab.focus();
    });
  });
};

const initializeInspectorResults = () => {
  document
    .querySelectorAll(SELECTORS.placeResult)
    .forEach((result) => {
      result.addEventListener("click", () => {
        openPlace(result.dataset.placeResult);
        activateInspectorTab("map");
      });
    });
};

const initializeSidebarToggle = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const toggle = document.querySelector(
    SELECTORS.sidebarToggle
  );
  const icon = document.querySelector(
    SELECTORS.sidebarToggleIcon
  );

  if (!shell || !toggle || !icon) {
    return;
  }

  const syncSidebarToggleState = () => {
    const isCollapsed = shell.classList.contains(
      "dashboard-shell--sidebar-collapsed"
    );

    toggle.setAttribute(
      "aria-label",
      isCollapsed
        ? "Expand sidebar"
        : "Collapse sidebar"
    );

    toggle.setAttribute(
      "aria-expanded",
      String(!isCollapsed)
    );

    icon.setAttribute(
      "data-lucide",
      isCollapsed
        ? "chevrons-right"
        : "chevrons-left"
    );

    hydrateDashboardIcons();
  };

  toggle.addEventListener("click", () => {
    shell.classList.toggle(
      "dashboard-shell--sidebar-collapsed"
    );

    syncSidebarToggleState();
  });

  syncSidebarToggleState();
};

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

const getFocusableElements = (container) =>
  Array.from(
    container.querySelectorAll(FOCUSABLE_SELECTOR)
  ).filter(
    (element) =>
      !element.closest(
        "[hidden], [aria-hidden='true'], [inert]"
      )
  );

const trapFocusWithin = (event, container) => {
  if (event.key !== "Tab") {
    return;
  }

  const focusableElements =
    getFocusableElements(container);

  if (focusableElements.length === 0) {
    event.preventDefault();
    return;
  }

  const firstElement = focusableElements[0];
  const lastElement =
    focusableElements[
      focusableElements.length - 1
    ];

  if (
    event.shiftKey &&
    document.activeElement === firstElement
  ) {
    event.preventDefault();
    lastElement.focus();
    return;
  }

  if (
    !event.shiftKey &&
    document.activeElement === lastElement
  ) {
    event.preventDefault();
    firstElement.focus();
  }
};

const setDrawerAccessibility = (
  drawer,
  isAvailable
) => {
  drawer.inert = !isAvailable;

  if (isAvailable) {
    drawer.removeAttribute("aria-hidden");
    return;
  }

  drawer.setAttribute("aria-hidden", "true");
};

const syncMobileDrawerAccessibility = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const sidebar = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const inspector = document.querySelector(
    SELECTORS.dashboardInspector
  );

  if (!shell || !sidebar || !inspector) {
    return;
  }

  const sidebarIsMobile =
    window.innerWidth <= 760;
  const inspectorIsMobile =
    window.innerWidth <= 900;

  setDrawerAccessibility(
    sidebar,
    !sidebarIsMobile ||
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
  );

  setDrawerAccessibility(
    inspector,
    !inspectorIsMobile ||
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
  );
};

const updateBodyScrollLock = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );

  if (!shell) {
    return;
  }

  const hasOpenOverlay =
    shell.classList.contains(
      "dashboard-shell--mobile-sidebar-open"
    ) ||
    shell.classList.contains(
      "dashboard-shell--mobile-inspector-open"
    );

  document.body.style.overflow = hasOpenOverlay
    ? "hidden"
    : "";
};

const setMobileSidebarOpen = (isOpen, restoreFocus = false) => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const sidebar = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const toggle = document.querySelector(
    SELECTORS.mobileSidebarToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.sidebarBackdrop
  );

  if (!shell || !sidebar || !toggle || !backdrop) {
    return;
  }

  shell.classList.toggle(
    "dashboard-shell--mobile-sidebar-open",
    isOpen
  );

  toggle.setAttribute(
    "aria-expanded",
    String(isOpen)
  );

  toggle.setAttribute(
    "aria-label",
    isOpen
      ? "Close navigation"
      : "Open navigation"
  );

  backdrop.hidden = !isOpen;

  syncMobileDrawerAccessibility();

  if (isOpen) {
    const firstFocusable =
      getFocusableElements(sidebar)[0];

    firstFocusable?.focus();
  } else if (restoreFocus) {
    toggle.focus();
  }

  updateBodyScrollLock();
};

const setMobileInspectorOpen = (isOpen, restoreFocus = false) => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const inspector = document.querySelector(
    SELECTORS.dashboardInspector
  );
  const toggle = document.querySelector(
    SELECTORS.mobileInspectorToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.inspectorBackdrop
  );
  const closeButton = document.querySelector(
    SELECTORS.mobileInspectorClose
  );

  if (!shell || !inspector || !toggle || !backdrop) {
    return;
  }

  if (isOpen) {
    setMobileSidebarOpen(false);
  }

  shell.classList.toggle(
    "dashboard-shell--mobile-inspector-open",
    isOpen
  );

  toggle.setAttribute(
    "aria-expanded",
    String(isOpen)
  );

  toggle.setAttribute(
    "aria-label",
    isOpen
      ? "Close map and place details"
      : "Open map and place details"
  );

  backdrop.hidden = !isOpen;

  syncMobileDrawerAccessibility();

  if (isOpen) {
    closeButton?.focus();
  } else if (restoreFocus) {
    toggle.focus();
  }

  updateBodyScrollLock();
};

const initializeMobileSidebar = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const drawer = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const toggle = document.querySelector(
    SELECTORS.mobileSidebarToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.sidebarBackdrop
  );

  if (!shell || !drawer || !toggle || !backdrop) {
    return;
  }

  toggle.addEventListener("click", () => {
    const isOpen = shell.classList.contains(
      "dashboard-shell--mobile-sidebar-open"
    );

    setMobileSidebarOpen(!isOpen);
  });

  backdrop.addEventListener("click", () => {
    setMobileSidebarOpen(false, true);
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Tab" &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      trapFocusWithin(event, drawer);
    }

    if (
      event.key === "Escape" &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      setMobileSidebarOpen(false, true);
    }
  });

  window.addEventListener("resize", () => {
    if (
      window.innerWidth > 760 &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      setMobileSidebarOpen(false);
    }

    syncMobileDrawerAccessibility();
  });
};

const initializeMobileInspector = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const drawer = document.querySelector(
    SELECTORS.dashboardInspector
  );
  const toggle = document.querySelector(
    SELECTORS.mobileInspectorToggle
  );
  const closeButton = document.querySelector(
    SELECTORS.mobileInspectorClose
  );
  const backdrop = document.querySelector(
    SELECTORS.inspectorBackdrop
  );

  if (
    !shell ||
    !drawer ||
    !toggle ||
    !closeButton ||
    !backdrop
  ) {
    return;
  }

  toggle.addEventListener("click", () => {
    const isOpen = shell.classList.contains(
      "dashboard-shell--mobile-inspector-open"
    );

    setMobileInspectorOpen(!isOpen);
  });

  closeButton.addEventListener("click", () => {
    setMobileInspectorOpen(false, true);
  });

  backdrop.addEventListener("click", () => {
    setMobileInspectorOpen(false, true);
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Tab" &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      trapFocusWithin(event, drawer);
    }

    if (
      event.key === "Escape" &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      setMobileInspectorOpen(false, true);
    }
  });

  window.addEventListener("resize", () => {
    if (
      window.innerWidth > 900 &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      setMobileInspectorOpen(false);
    }

    syncMobileDrawerAccessibility();
  });
};

const searchPlaces = async (
  query,
  {
    signal,
    filters = {},
  } = {}
) => {
  const response = await fetch("/api/v1/search", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    signal,
    body: JSON.stringify({
      query,
      location: {
        latitude: selectedLocation.latitude,
        longitude: selectedLocation.longitude,
      },
      filters,
    }),
  });

  let data = {};

  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    const message =
      data.error?.message ||
      "CityGuide could not complete your search.";

    throw new Error(message);
  }

  return data;
};

const continueSearchConversation = async (
  sessionId,
  message,
  { signal } = {}
) => {
  const response = await fetch(
    `/api/v1/search/${encodeURIComponent(sessionId)}/continue`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      signal,
      body: JSON.stringify({
        message,
      }),
    }
  );

  let data = {};

  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    const error = new Error(
      data.error?.message ||
        "CityGuide could not continue the conversation."
    );

    error.status = response.status;

    throw error;
  }

  return data;
};

const applyContinuationSearchResponse = (
  response,
  status
) => {
  const action =
    typeof response.action === "string"
      ? response.action
      : "";

  const updatesSearchResults =
    action === "run_new_search" ||
    action === "refine_results";

  if (!updatesSearchResults) {
    status.textContent =
      action === "clarify"
        ? "More information is needed."
        : "Conversation continued.";

    return;
  }

  if (
    typeof response.session_id === "string" &&
    response.session_id
  ) {
    activeSearchSessionId =
      response.session_id;
  }

  if (
    typeof response.query === "string" &&
    response.query.trim()
  ) {
    currentSearchQuery =
      response.query.trim();
  }

  syncResultFilters(response.filters);

  currentSearchPlaces =
    Array.isArray(response.results)
      ? [...response.results]
      : [];

  currentFilterStatus =
    normalizeFilterStatus(
      response.filter_status
    );

  if (currentSearchPlaces.length === 0) {
    applySearchResults([]);

    showResultsState({
      title:
        currentFilterStatus?.title ||
        "No matching places found",
      message:
        currentFilterStatus?.message ||
        (
          "Try changing your wording or " +
          "broadening your search."
        ),
    });

    status.textContent =
      "Search complete. No matching places found.";

    return;
  }

  hideResultsState();
  renderFilteredSearchResults();

  const resultCount =
    Number.isInteger(response.result_count)
      ? response.result_count
      : currentSearchPlaces.length;

  status.textContent =
    action === "refine_results"
      ? (
          `Results refined. Found ` +
          `${resultCount} results.`
        )
      : (
          `New search complete. Found ` +
          `${resultCount} results.`
        );
};


const setSearchLoadingState = (isLoading) => {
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

const setSearchProgressItemsState = (state) => {
  document
    .querySelectorAll(SELECTORS.searchProgressItems)
    .forEach((item) => {
      item.dataset.progressState = state;
    });
};

const setSearchErrorState = () => {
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

const hideResultsState = () => {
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

const showResultsState = ({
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

const applySearchResults = (places) => {
  const normalizedPlaces =
    updateCurrentPlaces(places);

  renderRecommendationCards(normalizedPlaces);
  renderInspectorResults(normalizedPlaces);
  void loadPlaceTips(normalizedPlaces);
  void loadStudentDeals();

  if (normalizedPlaces.length > 0) {
    void renderMapMarkers(
      normalizedPlaces
    ).then(() => {
      selectPlace(normalizedPlaces[0].id);
    });
  } else {
    clearMapMarkers();
    clearSelectedPlaceDetails();
  }
};

const clearSearchResults = () => {
  currentSearchPlaces = [];
  currentFilterStatus = null;
  applySearchResults([]);
};

const initializeDashboardSearch = () => {
  const form = document.querySelector(
    SELECTORS.searchForm
  );

  const input = document.querySelector(
    SELECTORS.searchInput
  );

  const submitButton = document.querySelector(
    SELECTORS.searchSubmit
  );

  const status = document.querySelector(
    SELECTORS.searchStatus
  );

  if (!form || !input || !submitButton || !status) {
    return;
  }

  const updateSubmitState = () => {
    submitButton.disabled =
      input.value.trim().length === 0;
  };

  input.addEventListener("input", updateSubmitState);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const query = input.value.trim();

    if (!query) {
      status.textContent =
        "Please enter a search query.";
      updateSubmitState();
      input.focus();
      return;
    }

    const requestId = ++latestSearchRequestId;
    const isFollowUp =
      typeof activeSearchSessionId === "string" &&
      activeSearchSessionId.length > 0;

    appendConversationMessage({
      role: "user",
      text: query,
    });

    const pendingAssistantMessage =
      appendConversationMessage({
        role: "assistant",
        text: isFollowUp
          ? "Reviewing your current results..."
          : "Searching for local places...",
        pending: true,
      });

    input.value = "";

    input.disabled = true;
    submitButton.disabled = true;

    if (isFollowUp) {
      status.textContent =
        "Continuing the current conversation.";
    } else {
      currentSearchQuery = query;
      lastAppliedFilterSignature =
        buildFilterSignature(
          buildActiveSearchFilters()
        );

      setSearchLoadingState(true);
      hideResultsState();

      status.textContent =
        "Searching for local businesses.";
    }

    let searchFailed = false;

    const controller = new AbortController();
    const timeoutId = window.setTimeout(
      () => controller.abort(),
      SEARCH_TIMEOUT_MILLISECONDS
    );

    try {
      if (isFollowUp) {
        const continuationResponse =
          await continueSearchConversation(
            activeSearchSessionId,
            query,
            {
              signal: controller.signal,
            }
          );

        if (requestId !== latestSearchRequestId) {
          return;
        }

        const assistantResponse =
          typeof continuationResponse.response ===
            "string"
            ? continuationResponse.response.trim()
            : "";

        updateConversationMessage(
          pendingAssistantMessage,
          assistantResponse ||
            "I updated the conversation."
        );

        applyContinuationSearchResponse(
          continuationResponse,
          status
        );

        return;
      }

      const searchResponse = await searchPlaces(query, {
        signal: controller.signal,
        filters: buildActiveSearchFilters(),
      });

      if (requestId !== latestSearchRequestId) {
        return;
      }

      activeSearchSessionId =
        typeof searchResponse.search_id === "string"
          ? searchResponse.search_id
          : null;

      currentFilterStatus =
        normalizeFilterStatus(
          searchResponse.filter_status
        );

      if (searchResponse.results.length === 0) {
        const emptyFilterStatus =
          currentFilterStatus;

        clearSearchResults();
        currentFilterStatus =
          emptyFilterStatus;

        updateConversationMessage(
          pendingAssistantMessage,
          "I couldn’t find matching places for that request. " +
            "Try changing the wording or broadening your search."
        );

        showResultsState({
          title:
            currentFilterStatus?.title ||
            "No matching places found",
          message:
            currentFilterStatus?.message ||
            (
              "Try changing your wording, increasing " +
              "the distance, or removing one preference."
            ),
        });

        status.textContent =
          "Search complete. No matching places found.";

        return;
      }

      status.textContent =
        `Search complete. Found ` +
        `${searchResponse.result_count} results.`;

      currentSearchPlaces = [
        ...searchResponse.results,
      ];

      currentFilterStatus =
        normalizeFilterStatus(
          searchResponse.filter_status
        );

      renderFilteredSearchResults();

      const assistantResponse =
        typeof searchResponse.assistant_response === "string"
          ? searchResponse.assistant_response.trim()
          : "";

      updateConversationMessage(
        pendingAssistantMessage,
        assistantResponse ||
          buildSearchResultMessage(
            query,
            searchResponse.result_count
          )
      );

      console.log(
        "CityGuide search response:",
        searchResponse
      );
    } catch (error) {
      if (requestId !== latestSearchRequestId) {
        return;
      }

      if (!isFollowUp) {
        clearSearchResults();
      }

      searchFailed = true;

      if (
        isFollowUp &&
        error instanceof Error &&
        error.status === 404
      ) {
        activeSearchSessionId = null;
      }

      const requestTimedOut =
        error instanceof Error &&
        error.name === "AbortError";

      const message = requestTimedOut
        ? "The search took too long. Please try again."
        : error instanceof Error
        ? error.message
        : "CityGuide could not complete your search.";

      status.textContent = message;

      updateConversationMessage(
        pendingAssistantMessage,
        requestTimedOut
          ? isFollowUp
            ? "The follow-up took too long. Please try again."
            : "The local search took too long. Please try again."
          : isFollowUp
          ? "I couldn’t continue this conversation right now. " +
            "Please try again."
          : "I couldn’t load local recommendations right now. " +
            "Please try again."
      );

      if (!isFollowUp) {
        showResultsState({
          title: "We could not complete your search",
          message,
          isError: true,
        });
      }

      console.error("CityGuide search failed:", error);
    } finally {
      window.clearTimeout(timeoutId);

      if (requestId !== latestSearchRequestId) {
        return;
      }

      if (!isFollowUp) {
        if (searchFailed) {
          setSearchErrorState();
        } else {
          setSearchLoadingState(false);
        }
      }
      input.disabled = false;
      updateSubmitState();
      input.focus();
    }
  });

  updateSubmitState();
};

const initializeConversation = () => {
  appendConversationMessage({
    role: "assistant",
    text:
      "Hi! Tell me what kind of place, service, food, or activity " +
      `you are looking for near ${selectedLocation.label}.`,
  });
};

const initializeLocationSelector = () => {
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
              "CityGuide reverse geocoding failed:",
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
            "CityGuide geolocation failed:",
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
              "CityGuide could not use that location.";

            console.error(
              "CityGuide location selection failed:",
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
        "CityGuide location autocomplete failed:",
        error
      );
    });
};

const initializeNewChat = () => {
  const button = document.querySelector(
    SELECTORS.newChatButton
  );

  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!button || !conversation) {
    return;
  }

  button.addEventListener("click", () => {
    setDashboardView("explore");

    activeSearchSessionId = null;
    currentSearchQuery = null;
    currentFilterStatus = null;
    lastAppliedFilterSignature = "";
    resetResultFilters();
    latestSearchRequestId += 1;

    clearSearchResults();
    conversation.replaceChildren();

    initializeConversation();
    setSearchProgressItemsState("ready");

    const status = document.querySelector(
      SELECTORS.searchStatus
    );

    if (status) {
      status.textContent =
        "Ready for a new local search.";
    }

    resetSearchComposer();

    document
      .querySelector(SELECTORS.searchInput)
      ?.focus();
  });
};

const initializeProfileMenu = () => {
  const menu = document.querySelector(
    SELECTORS.profileMenu
  );

  const trigger = document.querySelector(
    SELECTORS.profileMenuTrigger
  );

  const popover = document.querySelector(
    SELECTORS.profileMenuPopover
  );

  if (!menu || !trigger || !popover) {
    return;
  }

  const setMenuOpen = (isOpen) => {
    trigger.setAttribute(
      "aria-expanded",
      String(isOpen)
    );

    popover.hidden = !isOpen;
  };

  trigger.addEventListener("click", () => {
    const isOpen =
      trigger.getAttribute("aria-expanded") ===
      "true";

    setMenuOpen(!isOpen);
  });

  document.addEventListener("click", (event) => {
    if (
      event.target instanceof Node &&
      !menu.contains(event.target)
    ) {
      setMenuOpen(false);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }

    setMenuOpen(false);
    trigger.focus();
  });
};

const initializeDashboard = () => {
  updateLocationLabels();
  initializeLocationSelector();
  initializeConversation();
  initializeProfileMenu();
  setSearchProgressItemsState("ready");
  initializeFilterChips();
  initializeRecommendationCards();
  initializeSavedPlaces();
  initializeUsageCounts();
  initializeSearchTextSharing();
  initializePlaceTipForm();
  initializeDashboardNavigation();
  initializeDiscoveryHub();
  initializeStudentDeals();
  initializeDealSubmission();
  initializeDealReview();
  initializeInspectorTabs();
  initializeInspectorResults();
  activateInspectorTab("map");
  initializeSidebarToggle();
  initializeMobileSidebar();
  initializeMobileInspector();
  initializeNewChat();
  initializeDashboardSearch();
  syncMobileDrawerAccessibility();
};

document.addEventListener("DOMContentLoaded", initializeDashboard);

if (typeof window.requestIdleCallback === "function") {
  window.requestIdleCallback(hydrateDashboardIcons);
} else {
  window.setTimeout(hydrateDashboardIcons, 0);
}
