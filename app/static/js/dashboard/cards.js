// One place as a card or a row, and its links.

import {
  buildDirectionsUrl,
  buildPhoneUrl,
  buildPlacePhotoUrl,
  buildWebsiteUrl,
  formatDistance,
  formatOpenStatus,
  formatPriceLevel,
  formatRating,
  getRecommendationImageClass,
} from "./places.js";
import { PLACE_LINK_ACTIONS } from "./usage.js";

export const createPlaceAction = ({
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

export const updatePlaceAction = (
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

const REASON_ICONS = {
  met: { name: "check", label: "" },
  not_met: { name: "x", label: "Does not match: " },
  unknown: { name: "circle-help", label: "" },
};

export const createReasonItem = (reason) => {
  const { status, text } =
    typeof reason === "string"
      ? { status: "met", text: reason }
      : reason;
  const { name, label } =
    REASON_ICONS[status] || REASON_ICONS.unknown;
  const listItem = document.createElement("li");
  const icon = document.createElement("span");

  icon.setAttribute("aria-hidden", "true");
  icon.setAttribute("data-lucide", name);
  listItem.dataset.status = status;

  if (label) {
    const hiddenLabel = document.createElement("span");
    hiddenLabel.className = "sr-only";
    hiddenLabel.textContent = label;
    listItem.append(hiddenLabel);
  }

  listItem.prepend(icon);
  listItem.append(document.createTextNode(text));

  return listItem;
};

const createRecommendationImage = (place, index) => {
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

  return image;
};

export const createRecommendationCard = (place, index) => {
  const card = document.createElement("article");

  card.className = "recommendation-card";
  card.dataset.recommendationCard = "";
  card.dataset.placeId = place.id;
  card.tabIndex = 0;

  if (index === 0) {
    card.classList.add("recommendation-card--selected");
  }

  const image = createRecommendationImage(place, index);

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

export const createInspectorResult = (place, index) => {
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
