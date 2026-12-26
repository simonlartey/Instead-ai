// The two requests of a search.

import { selectedLocation } from "./location.js";

export const searchPlaces = async (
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
      "Instead could not complete your search.";

    throw new Error(message);
  }

  return data;
};

export const continueSearchConversation = async (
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
        "Instead could not continue the conversation."
    );

    error.status = response.status;

    throw error;
  }

  return data;
};
