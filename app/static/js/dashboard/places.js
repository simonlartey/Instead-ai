// The places of the latest search, and how their facts are written.

export let PLACES = {};

export const formatPriceLevel = (priceLevel) => {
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

export const formatRating = (rating) => {
  if (typeof rating !== "number") {
    return "Not rated";
  }

  return String(rating);
};

export const formatDistance = (distanceMiles) => {
  if (typeof distanceMiles !== "number") {
    return "Distance unavailable";
  }

  return `${distanceMiles} mi`;
};

export const formatOpenStatus = (openNow) => {
  if (openNow === true) {
    return "Open now";
  }

  if (openNow === false) {
    return "Closed";
  }

  return "Hours unavailable";
};

export const buildDirectionsUrl = (place) => {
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

export const buildPhoneUrl = (phone) => {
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

export const buildWebsiteUrl = (website) => {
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

export const buildPlacePhotoUrl = (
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

export const getPhotoAttributionNames = (photo) => {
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

export const getRecommendationImageClass = (index) => {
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

export const updateCurrentPlaces = (places) => {
  const normalizedPlaces = places.map(
    normalizePlaceForDashboard
  );

  PLACES = Object.fromEntries(
    normalizedPlaces.map((place) => [
      place.id,
      place,
    ])
  );

  return normalizedPlaces;
};

export const getSelectedPlace = () =>
  PLACES[
    document.querySelector("[data-place-tips]")?.dataset
      .tipsPlaceId
  ] || null;
const EARTH_RADIUS_MILES = 3958.8;

export const getMilesBetween = (from, to) => {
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
