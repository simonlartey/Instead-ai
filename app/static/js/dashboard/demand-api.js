// Requests to the part of the API about local demand.

import { SEARCH_TIMEOUT_MILLISECONDS } from "./constants.js";

export const requestDemand = async (path, method = "GET", body = undefined) => {
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(SEARCH_TIMEOUT_MILLISECONDS),
  });
  const result = await response.json().catch(() => null);

  if (!response.ok || !result) {
    const error = new Error("The request failed.");

    error.status = response.status;
    error.userMessage = result?.error?.message;
    throw error;
  }

  return result;
};
