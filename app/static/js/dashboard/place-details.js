// Everything about the place that somebody chose.

import { createReasonItem, updatePlaceAction } from "./cards.js";
import { SELECTORS } from "./constants.js";
import { hydrateDashboardIcons } from "./dom.js";
import {
  buildDirectionsUrl,
  buildPhoneUrl,
  buildPlacePhotoUrl,
  buildWebsiteUrl,
  formatDistance,
  formatOpenStatus,
  formatPriceLevel,
  getPhotoAttributionNames,
  PLACES,
} from "./places.js";
import { updateSavedPlaceButtons } from "./saved-state.js";
import { showPlaceTips } from "./tips.js";

let latestHeroPhotoRequestId = 0;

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

export const updatePlaceDetails = (placeId) => {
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
    ...(place.reasons || []).map(createReasonItem)
  );

  showPlaceTips(place.id);
  hydrateDashboardIcons();
};

export const clearSelectedPlaceDetails = () => {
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
