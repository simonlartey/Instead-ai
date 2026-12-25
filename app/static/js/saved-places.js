// The Saved Places page. It shares helpers with dashboard.js, which
// keeps the list of saved places itself.

const SAVED_DETAILS_PER_REQUEST = 25;
const SAVED_PLACES_PER_CITY = 6;
// Compact rows are short, so more of them fit.
const COMPACT_PLACES_PER_CITY = 15;
const SAVED_LAYOUT_STORAGE_KEY = "instead:saved-places-layout";
const NEARBY_CITY_MILES = 30;
const EARTH_RADIUS_MILES = 3958.8;
const NO_CITY = "Other places";

// What the user chose on the page. Kept until the page is closed.
const savedPlacesView = {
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

let savedPlaceDetailsRequest = null;
let savedCardObserver = null;
let liveDetailsTimer = null;
let liveDetailsFailed = false;
const waitingForLiveDetails = new Set();
const liveDetailsRequests = new Map();

// Cards are reused, because Google charges for every photo request.
const savedCards = new Map();

const getMilesBetween = (from, to) => {
  if (
    ![from, to].every(
      (point) =>
        Number.isFinite(point?.latitude) &&
        Number.isFinite(point?.longitude)
    )
  ) {
    return null;
  }

  const toRadians = (degrees) => (degrees * Math.PI) / 180;
  const latitude = toRadians(to.latitude - from.latitude) / 2;
  const longitude = toRadians(to.longitude - from.longitude) / 2;
  const haversine =
    Math.sin(latitude) ** 2 +
    Math.cos(toRadians(from.latitude)) *
      Math.cos(toRadians(to.latitude)) *
      Math.sin(longitude) ** 2;

  return 2 * EARTH_RADIUS_MILES * Math.asin(Math.sqrt(haversine));
};

const compareMiles = (first, second) =>
  (first ?? Infinity) - (second ?? Infinity) || 0;

const formatMiles = (miles) => {
  if (miles >= 100) {
    return `${Math.round(miles).toLocaleString()} mi`;
  }

  return `${miles.toFixed(1)} mi`;
};

const getSavedPlaceEntries = () =>
  Array.from(savedPlaceIds)
    .filter((placeId) => savedPlaceDetails.has(placeId))
    .map((placeId) => {
      const place = savedPlaceDetails.get(placeId);

      return {
        placeId,
        place,
        city: place?.city || NO_CITY,
        // Measured here, because the chosen location can change.
        miles: getMilesBetween(selectedLocation, place),
      };
    });

const matchesSavedPlacesView = ({ placeId, place, city }) => {
  const search = savedPlacesView.search.trim().toLowerCase();

  return (
    isInChosenList(placeId) &&
    (!savedPlacesView.city || city === savedPlacesView.city) &&
    (!savedPlacesView.category ||
      place?.category === savedPlacesView.category) &&
    (!search ||
      Boolean(place?.name.toLowerCase().includes(search)))
  );
};

// A few reviews count for less, as they do in search.
const getWeighedRating = (place) => {
  const reviews = place?.review_count || 0;

  return typeof place?.rating === "number"
    ? (place.rating * reviews + 4 * 20) / (reviews + 20)
    : 0;
};

const SAVED_PLACE_ORDERS = {
  // The list is already in this order.
  recent: () => 0,
  nearest: (first, second) =>
    compareMiles(first.miles, second.miles),
  rated: (first, second) =>
    getWeighedRating(second.place) -
    getWeighedRating(first.place),
};

const groupSavedPlacesByCity = (entries) => {
  const groups = new Map();

  entries.forEach((entry) => {
    if (!groups.has(entry.city)) {
      groups.set(entry.city, []);
    }

    groups.get(entry.city).push(entry);
  });

  return Array.from(groups, ([city, places]) => ({
    city,
    places: places.sort(
      SAVED_PLACE_ORDERS[savedPlacesView.sort]
    ),
    miles: places
      .map(({ miles }) => miles)
      .sort(compareMiles)[0],
  })).sort((first, second) =>
    first.city === NO_CITY
      ? 1
      : second.city === NO_CITY
        ? -1
        : compareMiles(first.miles, second.miles)
  );
};

const hasSavedPlacesFilter = () =>
  Boolean(
    getChosenList() ||
      savedPlacesView.search.trim() ||
      savedPlacesView.city ||
      savedPlacesView.category ||
      savedPlacesView.openNow
  );

const isSavedCityOpen = ({ city, miles }, index) => {
  if (hasSavedPlacesFilter()) {
    return true;
  }

  return (
    savedPlacesView.opened.get(city) ??
    (index === 0 || (miles ?? Infinity) <= NEARBY_CITY_MILES)
  );
};

const createSavedIcon = (iconName) => {
  const icon = document.createElement("span");

  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("data-lucide", iconName);

  return icon;
};

const createSavedElement = (tagName, className, text = "") => {
  const element = document.createElement(tagName);

  element.className = className;
  element.textContent = text;

  return element;
};

const createSavedCardPhoto = (placeId) => {
  const photo = createSavedElement("div", "saved-card-photo");
  const button = createSavedElement("button", "save-place-button");

  button.type = "button";
  button.dataset.placeId = placeId;
  button.setAttribute("data-place-save-button", "");
  button.append(createSavedIcon("heart"));
  photo.append(createSavedIcon("map-pin"), button);

  return photo;
};

const showSavedCardPhoto = (card, place) => {
  const frame = card.querySelector(".saved-card-photo");
  const photo = place?.photos?.[0];
  const url = buildPlacePhotoUrl(photo, 800);

  if (!url || frame.dataset.requested) {
    return;
  }

  frame.dataset.requested = "true";

  const image = document.createElement("img");
  const authors = getPhotoAttributionNames(photo);

  image.src = url;
  image.alt = "";
  image.decoding = "async";
  image.addEventListener("error", () => {
    image.remove();
    frame.querySelector(".saved-card-credit")?.remove();
  });
  frame.prepend(image);

  if (authors.length > 0) {
    frame.append(
      createSavedElement(
        "span",
        "saved-card-credit",
        `Photo: ${authors.join(", ")}`
      )
    );
  }
};

const hasLiveDetails = (place) => place?.open_now !== undefined;

const createSavedCardFacts = (place, miles) => {
  const facts = createSavedElement("p", "saved-card-facts");
  const add = (className, text) =>
    facts.append(createSavedElement("span", className, text));

  if (typeof place.rating === "number") {
    const rating = createSavedElement("span", "rating");
    const reviews = Number.isInteger(place.review_count)
      ? ` (${place.review_count.toLocaleString()})`
      : "";

    rating.append(
      createSavedElement("span", "", "★"),
      ` ${place.rating}${reviews}`
    );
    facts.append(rating);
  }

  if (formatPriceLevel(place.price_level)) {
    add("", formatPriceLevel(place.price_level));
  }

  if (miles !== null) {
    add("", formatMiles(miles));
  }

  if (place.permanently_closed) {
    add(
      "saved-card-status saved-card-status--closed",
      "Permanently closed"
    );
  } else if (typeof place.open_now === "boolean") {
    add(
      place.open_now
        ? "saved-card-status"
        : "saved-card-status saved-card-status--closed",
      formatOpenStatus(place.open_now)
    );
  }

  return facts;
};

const createSavedCardActions = (place) => {
  const actions = createSavedElement("div", "saved-card-actions");

  actions.append(
    createPlaceAction({
      iconName: "navigation",
      label: "Directions",
      ariaLabel: `Get directions to ${place.name}`,
      url: buildDirectionsUrl(place),
    })
  );

  [
    {
      iconName: "phone",
      ariaLabel: `Call ${place.name}`,
      url: buildPhoneUrl(place.phone),
    },
    {
      iconName: "globe-2",
      ariaLabel: `Visit ${place.name} website`,
      url: buildWebsiteUrl(place.website),
    },
  ]
    .filter(({ url }) => url)
    .forEach((action) => {
      const link = createPlaceAction({ ...action, label: "" });

      link.title = action.ariaLabel;
      actions.append(link);
    });
  actions.append(createListPickerButton(place));

  return actions;
};

const fillSavedCard = (card, { place, miles }) => {
  card
    .querySelector(".saved-card-facts")
    .replaceWith(createSavedCardFacts(place, miles));
  card
    .querySelector(".saved-card-actions")
    .replaceWith(createSavedCardActions(place));
};

const createSavedPlaceCard = (entry) => {
  const { placeId, place, miles } = entry;
  const card = createSavedElement("article", "saved-card");
  const copy = createSavedElement("div", "saved-card-copy");

  card.dataset.placeId = placeId;
  copy.append(
    createSavedElement(
      "h3",
      "",
      place?.name || "Place unavailable"
    )
  );
  card.append(createSavedCardPhoto(placeId), copy);

  if (!place) {
    copy.append(
      createSavedElement(
        "p",
        "saved-card-address",
        "The details of this place could not be loaded. " +
          "It may have closed or moved."
      )
    );

    return card;
  }

  copy.append(
    createSavedCardFacts(place, miles),
    createSavedElement(
      "p",
      "saved-card-address",
      `${place.category}, ${place.address.split(",")[0]}`
    ),
    createSavedCardActions(place)
  );

  return card;
};

const getSavedPlaceCard = (entry) => {
  const { placeId, place } = entry;
  const card = savedCards.get(placeId);
  // A place that could not be loaded may turn up in a later search.
  const isOutdated =
    place && !card?.querySelector(".saved-card-facts");

  if (!card || isOutdated) {
    savedCards.set(placeId, createSavedPlaceCard(entry));
  } else if (place) {
    // The distance changes with the chosen location.
    fillSavedCard(card, entry);
  }

  return savedCards.get(placeId);
};

const fetchLiveDetails = async (placeIds) => {
  const { places, unavailable } = await requestSavedPlaces(
    "/live-details",
    placeIds
  );

  [
    ...places,
    // Null means unknown, so the place is not looked up again.
    ...unavailable.map((id) => ({ id, open_now: null })),
  ].forEach((details) => {
    const place = savedPlaceDetails.get(details.id);

    if (place) {
      savedPlaceDetails.set(details.id, {
        ...place,
        ...details,
      });
    }
  });

  // Places removed on another device are not returned. Without this
  // they would be asked for again and again.
  placeIds.forEach((placeId) => {
    const place = savedPlaceDetails.get(placeId);

    if (place && !hasLiveDetails(place)) {
      savedPlaceIds.delete(placeId);
      updateSavedPlaceButtons(placeId);
    }
  });
  updateSavedCards(placeIds);
};

// Every lookup is paid for, so no place is looked up twice.
const loadLiveDetails = (placeIds) => {
  const missing = placeIds.filter((placeId) => {
    const place = savedPlaceDetails.get(placeId);

    return (
      place &&
      !hasLiveDetails(place) &&
      !liveDetailsRequests.has(placeId)
    );
  });

  while (missing.length > 0) {
    const batch = missing.splice(0, SAVED_DETAILS_PER_REQUEST);
    const request = fetchLiveDetails(batch).finally(() => {
      batch.forEach((id) => liveDetailsRequests.delete(id));
    });

    batch.forEach((id) => liveDetailsRequests.set(id, request));
  }

  return Promise.all(
    placeIds.map((id) => liveDetailsRequests.get(id))
  );
};

const updateSavedCards = (placeIds) => {
  const entries = new Map(
    getSavedPlaceEntries().map((entry) => [entry.placeId, entry])
  );

  document.querySelectorAll(".saved-card").forEach((card) => {
    const { placeId } = card.dataset;

    if (placeIds.includes(placeId) && entries.get(placeId)?.place) {
      fillSavedCard(card, entries.get(placeId));
    }
  });
  hydrateDashboardIcons();
};

const handleVisibleSavedCards = (observations, observer) => {
  observations
    .filter(({ isIntersecting }) => isIntersecting)
    .forEach(({ target }) => {
      const { placeId } = target.dataset;
      const place = savedPlaceDetails.get(placeId);

      observer.unobserve(target);

      // Compact rows have no photo, so none is paid for.
      if (!savedPlacesView.compact) {
        showSavedCardPhoto(target, place);
      }

      if (place && !hasLiveDetails(place)) {
        waitingForLiveDetails.add(placeId);
      }
    });

  // Cards that appear together are looked up together.
  window.clearTimeout(liveDetailsTimer);
  liveDetailsTimer = window.setTimeout(() => {
    const placeIds = Array.from(waitingForLiveDetails);

    waitingForLiveDetails.clear();
    // The cards still work without ratings and hours.
    loadLiveDetails(placeIds).catch(console.warn);
  }, 150);
};

const createSavedCityGroup = (group, index) => {
  const { city, places, miles } = group;
  const section = createSavedElement("section", "saved-city");
  const heading = document.createElement("h2");
  const toggle = createSavedElement("button", "saved-city-toggle");
  const grid = createSavedElement("div", "saved-city-grid");
  const open = isSavedCityOpen(group, index);
  const showsAll =
    savedPlacesView.complete.has(city) ||
    Boolean(savedPlacesView.search.trim());
  const shown = showsAll
    ? places
    : places.slice(
        0,
        savedPlacesView.compact
          ? COMPACT_PLACES_PER_CITY
          : SAVED_PLACES_PER_CITY
      );
  const count =
    places.length === 1 ? "1 place" : `${places.length} places`;

  grid.id = `saved-city-${index}`;
  grid.hidden = !open;
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", String(open));
  toggle.setAttribute("aria-controls", grid.id);
  toggle.append(
    createSavedElement("span", "saved-city-name", city),
    createSavedElement(
      "span",
      "saved-city-summary",
      miles === null
        ? count
        : `${count}, nearest ${formatMiles(miles)} away`
    ),
    createSavedIcon("chevron-down")
  );
  toggle.addEventListener("click", () => {
    savedPlacesView.opened.set(city, !open);
    drawSavedPlaces();
    document
      .querySelectorAll(".saved-city-toggle")
      [index]?.focus();
  });
  heading.append(toggle);
  section.append(heading, grid);

  if (!open) {
    return section;
  }

  grid.append(...shown.map(getSavedPlaceCard));

  if (shown.length < places.length) {
    const more = createSavedElement(
      "button",
      "saved-city-more",
      `Show all ${places.length} in ${city.split(",")[0]}`
    );

    more.type = "button";
    more.addEventListener("click", () => {
      savedPlacesView.complete.add(city);
      drawSavedPlaces();
      document
        .querySelectorAll(`#${grid.id} .saved-card a`)
        [0]?.focus({ preventScroll: true });
    });
    section.append(more);
  }

  return section;
};

// Sorting by rating and filtering by hours need details of places that
// are not on screen. They are loaded only when one of them is chosen.
const loadDetailsForChoices = async (entries) => {
  const status = document.querySelector(
    "[data-saved-places-live-status]"
  );
  const placeIds = entries
    .filter(({ place }) => place && !hasLiveDetails(place))
    .map(({ placeId }) => placeId);

  if (placeIds.length === 0 || liveDetailsFailed) {
    status.textContent = liveDetailsFailed
      ? "Some ratings and hours could not be loaded."
      : "";

    return;
  }

  status.textContent = "Checking ratings and hours…";

  try {
    await loadLiveDetails(placeIds);
  } catch (error) {
    console.warn(error);
    liveDetailsFailed = true;
  }

  drawSavedPlaces();
};

const updateSavedPlaceChoices = (name, values) => {
  const select = document.querySelector(
    `[data-saved-places-filter="${name}"]`
  );
  const [first] = select.options;

  if (!values.includes(savedPlacesView[name])) {
    savedPlacesView[name] = "";
  }

  select.replaceChildren(
    first,
    ...values.map((value) => new Option(value, value))
  );
  select.value = savedPlacesView[name];
  select.hidden = values.length < 2;
};

const drawSavedPlaces = () => {
  const list = document.querySelector(
    SELECTORS.savedPlacesList
  );
  const entries = getSavedPlaceEntries();
  const collectNames = (getName) =>
    Array.from(new Set(entries.map(getName)))
      .filter(Boolean)
      .sort((first, second) => first.localeCompare(second));

  updateSavedPlaceChoices(
    "city",
    collectNames(({ city }) => city)
  );
  updateSavedPlaceChoices(
    "category",
    collectNames(({ place }) => place?.category)
  );

  drawSavedLists();

  const candidates = entries.filter(matchesSavedPlacesView);
  const matches = savedPlacesView.openNow
    ? candidates.filter(({ place }) => place?.open_now === true)
    : candidates;
  const groups = groupSavedPlacesByCity(matches);

  list.replaceChildren(...groups.map(createSavedCityGroup));
  list.hidden = entries.length === 0;
  list.classList.toggle(
    "saved-places-list--compact",
    savedPlacesView.compact
  );
  document.querySelector(
    "[data-saved-places-tools]"
  ).hidden =
    entries.length === 0 ||
    // A filter that is on must stay in reach.
    (entries.length === 1 && !hasSavedPlacesFilter());
  document.querySelector(
    "[data-saved-places-no-match]"
  ).hidden =
    entries.length === 0 ||
    matches.length > 0 ||
    // It is not known yet which places are open.
    candidates.some(
      ({ place }) => place && !hasLiveDetails(place)
    );

  document.querySelector(
    "[data-saved-places-no-match]"
  ).textContent =
    getChosenList() && countPlacesInList(getChosenList()) === 0
      ? "This list is empty. Go to All places and use the list " +
        "button on a place to add it."
      : "No saved place matches. Try another name or filter.";

  entries.forEach(({ placeId }) =>
    updateSavedPlaceButtons(placeId)
  );
  hydrateDashboardIcons();

  if (savedPlacesView.openNow) {
    void loadDetailsForChoices(candidates);
  } else if (savedPlacesView.sort === "rated") {
    // Closed cities wait until they are opened.
    void loadDetailsForChoices(
      groups
        .filter(isSavedCityOpen)
        .flatMap(({ places }) => places)
    );
  } else {
    void loadDetailsForChoices([]);
  }

  savedCardObserver?.disconnect();
  savedCardObserver = new IntersectionObserver(
    handleVisibleSavedCards
  );
  list
    .querySelectorAll(".saved-card")
    .forEach((card) => savedCardObserver.observe(card));
};

const fetchSavedPlaceDetails = async () => {
  let placeIds;

  while (
    (placeIds = Array.from(savedPlaceIds)
      .filter((placeId) => !savedPlaceDetails.has(placeId))
      .slice(0, SAVED_DETAILS_PER_REQUEST)).length > 0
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
  const emptyState = document.querySelector(
    SELECTORS.savedPlacesEmpty
  );
  const status = document.querySelector(
    "[data-saved-places-status]"
  );
  const retryButton = document.querySelector(
    "[data-saved-places-retry]"
  );
  let failure = "";

  if (!emptyState || !status || !retryButton) {
    return;
  }

  status.textContent = "Loading your saved places…";
  emptyState.hidden = true;
  retryButton.hidden = true;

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

  try {
    await loadSavedLists();
  } catch (error) {
    console.warn(error);
    failure ||= describeSavedPlacesError(
      "Your lists could not be loaded.",
      error
    );
  }

  drawSavedPlaces();
  emptyState.hidden =
    Boolean(failure) || savedPlaceIds.size > 0;
  status.textContent = failure;
  retryButton.hidden = !failure;
};

// Private windows may refuse storage. The choice then lasts until the
// page is closed.
const readSavedLayout = () => {
  try {
    return (
      window.localStorage.getItem(SAVED_LAYOUT_STORAGE_KEY) ===
      "compact"
    );
  } catch {
    return false;
  }
};

const storeSavedLayout = (compact) => {
  try {
    window.localStorage.setItem(
      SAVED_LAYOUT_STORAGE_KEY,
      compact ? "compact" : "photos"
    );
  } catch (error) {
    console.warn(error);
  }
};

const initializeSavedLayout = () => {
  const button = document.querySelector(
    "[data-saved-places-compact]"
  );
  const showLayout = () =>
    button?.setAttribute(
      "aria-pressed",
      String(savedPlacesView.compact)
    );

  savedPlacesView.compact = readSavedLayout();
  showLayout();
  button?.addEventListener("click", () => {
    savedPlacesView.compact = !savedPlacesView.compact;
    storeSavedLayout(savedPlacesView.compact);
    showLayout();
    drawSavedPlaces();
  });
};

const initializeSavedPlacesView = () => {
  initializeSavedLayout();
  initializeSavedLists(drawSavedPlaces);

  document
    .querySelector("[data-saved-places-retry]")
    ?.addEventListener("click", () => {
      void renderSavedPlacesView();
    });

  document
    .querySelector("[data-saved-places-search]")
    ?.addEventListener("input", (event) => {
      savedPlacesView.search = event.target.value;
      drawSavedPlaces();
    });

  document
    .querySelectorAll("[data-saved-places-filter]")
    .forEach((select) => {
      select.addEventListener("change", () => {
        savedPlacesView[select.dataset.savedPlacesFilter] =
          select.value;
        liveDetailsFailed = false;
        drawSavedPlaces();
      });
    });

  document
    .querySelector("[data-saved-places-open-now]")
    ?.addEventListener("click", ({ currentTarget }) => {
      savedPlacesView.openNow = !savedPlacesView.openNow;
      liveDetailsFailed = false;
      currentTarget.setAttribute(
        "aria-pressed",
        String(savedPlacesView.openNow)
      );
      drawSavedPlaces();
    });
};
