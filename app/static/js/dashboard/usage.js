// What is counted, and the choice to share search text.

export const PLACE_LINK_ACTIONS = Object.freeze({
  navigation: "directions",
  "globe-2": "website",
  phone: "call",
});

export const recordPlaceAction = (action, placeId) => {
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

export const initializeUsageCounts = () => {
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

export const initializeSearchTextSharing = () => {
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
