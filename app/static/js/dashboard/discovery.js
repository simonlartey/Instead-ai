// Categories: moods, and collections that load when they are seen.

import { SELECTORS } from "./constants.js";
import { hydrateDashboardIcons } from "./dom.js";
import { selectedLocation } from "./location.js";
import { buildPlacePhotoUrl, getPhotoAttributionNames } from "./places.js";
import { setDashboardView } from "./views.js";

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
let discoveryObserver = null;
let discoveryLocationId = 0;
let discoveryMoodPhotos = {};
let moodPhotosLocationId = null;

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

  const photoUrl = buildPlacePhotoUrl(
    discoveryMoodPhotos[mood.id],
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

export const updateDiscoveryLocation = () => {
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

const fetchDiscoveryCollection = async (collection) => {
  const response = await fetch(
    "/api/v1/discovery",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        collection,
        location: {
          latitude: selectedLocation.latitude,
          longitude: selectedLocation.longitude,
        },
      }),
    }
  );
  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.error?.message ||
        "This collection could not be loaded."
    );
  }

  return data.places;
};

const loadDiscoveryCollection = async (section) => {
  const status = section.querySelector(
    "[data-discovery-collection-status]"
  );
  const retryButton = section.querySelector(
    "[data-discovery-retry]"
  );
  const locationId = discoveryLocationId;

  // Each load is a paid search, so it happens once per location.
  discoveryObserver?.unobserve(section);
  retryButton.hidden = true;
  status.textContent = "Finding places near you…";

  let places = [];
  let message = "";
  let failed = false;

  try {
    places = await fetchDiscoveryCollection(
      section.dataset.discoveryCollection
    );
    message =
      places.length === 0
        ? "No places were found here. Try another location."
        : "";
  } catch (error) {
    console.warn(error);
    failed = true;
    message =
      error instanceof TypeError
        ? "Check your connection and try again."
        : error.message;
  }

  // The person may have chosen another location in the meantime.
  if (locationId !== discoveryLocationId) {
    return;
  }

  status.textContent = message;
  retryButton.hidden = !failed;
  section
    .querySelector("[data-discovery-collection-places]")
    .replaceChildren(...places.map(createDiscoveryTile));
  section.classList.toggle(
    "discovery-collection--waiting",
    failed
  );
  hydrateDashboardIcons();
};

export const resetDiscoveryCollections = () => {
  discoveryLocationId += 1;
  discoveryMoodPhotos = {};

  document
    .querySelectorAll("[data-discovery-collection]")
    .forEach((section) => {
      section
        .querySelector("[data-discovery-collection-places]")
        .replaceChildren();
      section.querySelector(
        "[data-discovery-collection-status]"
      ).textContent = "";
      section.querySelector(
        "[data-discovery-retry]"
      ).hidden = true;
      section.classList.add("discovery-collection--waiting");

      // Observing again reports sections that are already visible.
      discoveryObserver?.unobserve(section);
      discoveryObserver?.observe(section);
    });
};

const renderDiscoveryMoods = () => {
  document
    .querySelector(SELECTORS.discoveryMoodGrid)
    ?.replaceChildren(
      ...DISCOVERY_MOODS.map(createDiscoveryMood)
    );
  hydrateDashboardIcons();
};

const loadDiscoveryMoodPhotos = async () => {
  const locationId = discoveryLocationId;

  // The photos take paid searches, so they load once per location.
  if (moodPhotosLocationId === locationId) {
    return;
  }

  moodPhotosLocationId = locationId;

  try {
    const response = await fetch("/api/v1/discovery/photos", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        location: {
          latitude: selectedLocation.latitude,
          longitude: selectedLocation.longitude,
        },
      }),
    });

    if (!response.ok) {
      throw new Error("The mood photos could not be loaded.");
    }

    const { photos } = await response.json();

    if (locationId === discoveryLocationId) {
      discoveryMoodPhotos = photos;
      renderDiscoveryMoods();
    }
  } catch (error) {
    // The cards still work without photos. Opening the page again
    // tries again.
    console.warn(error);

    if (moodPhotosLocationId === locationId) {
      moodPhotosLocationId = null;
    }
  }
};

export const renderDiscoveryHub = () => {
  renderDiscoveryMoods();
  updateDiscoveryLocation();
  void loadDiscoveryMoodPhotos();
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

export const initializeDiscoveryHub = () => {
  const categoriesView = document.querySelector(
    '[data-dashboard-view="categories"]'
  );

  if (!categoriesView) {
    return;
  }

  // Sections in a hidden view are not visible, so nothing loads
  // until the page is opened and scrolled to them.
  discoveryObserver = new IntersectionObserver((entries) => {
    entries
      .filter((entry) => entry.isIntersecting)
      .forEach((entry) => {
        void loadDiscoveryCollection(entry.target);
      });
  });
  resetDiscoveryCollections();

  categoriesView.addEventListener(
    "click",
    (event) => {
      if (event.target.closest("[data-discovery-retry]")) {
        void loadDiscoveryCollection(
          event.target.closest("[data-discovery-collection]")
        );

        return;
      }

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
