// Tips from students about a place.

import { renderPlaceDeals } from "./deals.js";
import { PLACES } from "./places.js";

let placeTips = {};
let placeTipsState = "loading";
let latestTipsRequestId = 0;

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

export const showPlaceTips = (placeId) => {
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

export const loadPlaceTips = async (places) => {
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

export const initializePlaceTipForm = () => {
  const form = document.querySelector("[data-place-tip-form]");

  form?.addEventListener("input", () => {
    updateTipCharacterCount(form);
  });

  form?.addEventListener("submit", (event) => {
    event.preventDefault();
    void submitPlaceTip(form);
  });
};
