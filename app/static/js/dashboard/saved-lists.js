// Lists of saved places. The lists filter the Saved Places page, which
// is drawn by saved-places.js.

import { SEARCH_TIMEOUT_MILLISECONDS } from "./constants.js";
import { createSavedElement, createSavedIcon } from "./dom.js";
import { savedPlaceIds, savedPlacesView } from "./saved-state.js";

const SAVED_LISTS_ENDPOINT = "/api/v1/saved-lists";

let savedLists = [];
let savedListsRequest = null;

// Draws the page again. Set by the page itself.
let redrawPlaces = () => {};

const requestSavedLists = async (
  path = "",
  method = "GET",
  body = undefined
) => {
  const response = await fetch(`${SAVED_LISTS_ENDPOINT}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(SEARCH_TIMEOUT_MILLISECONDS),
  });
  const result = await response.json().catch(() => null);

  if (!response.ok || !result) {
    const error = new Error("Saved lists request failed.");

    error.userMessage = result?.error?.message;
    throw error;
  }

  // Every answer holds all lists, also after a change.
  savedLists = result.lists;

  return result;
};

export const loadSavedLists = () => {
  savedListsRequest ||= requestSavedLists().catch((error) => {
    // Allow another attempt.
    savedListsRequest = null;
    throw error;
  });

  return savedListsRequest;
};

export const getChosenList = () =>
  savedLists.find(({ id }) => id === savedPlacesView.list);

export const isInChosenList = (placeId) => {
  const list = getChosenList();

  return !list || list.place_ids.includes(placeId);
};

// A place that was removed elsewhere may still be in the lists here.
export const countPlacesInList = (list) =>
  list.place_ids.filter((id) => savedPlaceIds.has(id)).length;

// The server takes a removed place out of its lists.
export const forgetSavedLists = () => {
  savedListsRequest = null;
};

const chooseSavedList = (listId) => {
  savedPlacesView.list = listId;
  redrawPlaces();
  document
    .querySelector('[data-saved-list][aria-pressed="true"]')
    ?.focus();
};

const createSavedListButton = (listId, name, count) => {
  const button = createSavedElement("button", "saved-list", name);

  button.type = "button";
  button.dataset.savedList = listId ?? "";
  button.setAttribute(
    "aria-pressed",
    String((getChosenList()?.id ?? null) === listId)
  );
  button.append(
    createSavedElement("span", "saved-list-count", String(count))
  );
  button.addEventListener("click", () => chooseSavedList(listId));

  return button;
};

export const drawSavedLists = () => {
  const chosen = getChosenList();

  document
    .querySelector("[data-saved-lists]")
    .replaceChildren(
      createSavedListButton(null, "All places", savedPlaceIds.size),
      ...savedLists.map((list) =>
        createSavedListButton(
          list.id,
          list.name,
          countPlacesInList(list)
        )
      )
    );
  document.querySelector("[data-saved-lists-bar]").hidden =
    savedPlaceIds.size === 0 && savedLists.length === 0;
  document.querySelector("[data-saved-list-tools]").hidden = !chosen;
};

const describeListError = (error) =>
  error.userMessage || "Check your connection and try again.";

/** Run a change that was asked for in a dialog, and show what failed. */
const changeSavedLists = async (dialog, change) => {
  const message = dialog.querySelector("[data-dialog-message]");
  const controls = Array.from(
    dialog.querySelectorAll("button, input")
  ).filter(({ disabled }) => !disabled);
  const focused = document.activeElement;

  message.textContent = "";
  controls.forEach((control) => {
    control.disabled = true;
  });

  try {
    return await change();
  } catch (error) {
    console.warn(error);
    message.textContent = describeListError(error);

    return null;
  } finally {
    controls.forEach((control) => {
      control.disabled = false;
    });

    if (dialog.open && dialog.contains(focused)) {
      focused.focus();
    }
  }
};

const openSavedListDialog = (name) => {
  const dialog = document.querySelector(
    `[data-saved-list-dialog="${name}"]`
  );

  dialog.querySelector("[data-dialog-message]").textContent = "";
  dialog.showModal();

  return dialog;
};

/** Name a new list, or rename the chosen one. */
const openListNameDialog = (list = null) => {
  const dialog = openSavedListDialog("name");
  const input = dialog.querySelector("input");

  dialog.dataset.listId = list?.id ?? "";
  dialog.querySelector("h2").textContent = list
    ? "Rename list"
    : "New list";
  dialog.querySelector('[type="submit"]').textContent = list
    ? "Save name"
    : "Create list";
  input.value = list?.name ?? "";
  input.focus();
  input.select();
};

const submitListName = async (event) => {
  event.preventDefault();

  const dialog = event.target.closest("dialog");
  const { listId } = dialog.dataset;
  const name = dialog.querySelector("input").value;
  const result = await changeSavedLists(dialog, () =>
    listId
      ? requestSavedLists(`/${listId}`, "PATCH", { name })
      : requestSavedLists("", "POST", { name })
  );

  if (result) {
    dialog.close();
    chooseSavedList(result.created_id ?? savedPlacesView.list);
  }
};

const openDeleteListDialog = () => {
  const { name } = getChosenList();
  const dialog = openSavedListDialog("delete");

  dialog.querySelector("h2").textContent = `Delete “${name}”?`;
};

const deleteChosenList = async (event) => {
  const dialog = event.target.closest("dialog");
  const result = await changeSavedLists(dialog, () =>
    requestSavedLists(`/${savedPlacesView.list}`, "DELETE")
  );

  if (result) {
    dialog.close();
    chooseSavedList(null);
  }
};

const setPlaceInList = (listId, placeId, isIncluded) =>
  requestSavedLists(
    `/${listId}/places${isIncluded ? "" : "/remove"}`,
    "POST",
    { place_ids: [placeId] }
  );

const createListChoice = (list, placeId) => {
  const label = createSavedElement("label", "saved-list-choice");
  const input = document.createElement("input");

  input.type = "checkbox";
  input.checked = list.place_ids.includes(placeId);
  input.addEventListener("change", async () => {
    const result = await changeSavedLists(
      input.closest("dialog"),
      () => setPlaceInList(list.id, placeId, input.checked)
    );

    if (!result) {
      input.checked = !input.checked;
    }
  });
  label.append(
    input,
    createSavedElement("span", "", list.name)
  );

  return label;
};

const drawListChoices = (dialog) => {
  const { placeId } = dialog.dataset;

  dialog
    .querySelector("[data-list-choices]")
    .replaceChildren(
      ...savedLists.map((list) => createListChoice(list, placeId))
    );
};

/** Choose the lists that a saved place is in. */
const openListPicker = async (place) => {
  const dialog = openSavedListDialog("places");

  dialog.dataset.placeId = place.id;
  dialog.querySelector("h2").textContent = place.name;
  dialog.querySelector("input[type='text']").value = "";
  drawListChoices(dialog);

  // The first attempt may have failed.
  await changeSavedLists(dialog, loadSavedLists);

  if (dialog.dataset.placeId === place.id) {
    drawListChoices(dialog);
  }
};

const submitListWithPlace = async (event) => {
  event.preventDefault();

  const dialog = event.target.closest("dialog");
  const input = dialog.querySelector("input[type='text']");
  const { placeId } = dialog.dataset;
  const result = await changeSavedLists(dialog, async () => {
    const { created_id: listId } = await requestSavedLists(
      "",
      "POST",
      { name: input.value }
    );

    // The list exists now, even if adding the place fails.
    input.value = "";

    return setPlaceInList(listId, placeId, true);
  });

  drawListChoices(dialog);

  if (result) {
    input.focus();
  }
};

export const createListPickerButton = (place) => {
  const button = createSavedElement("button", "");

  button.type = "button";
  button.dataset.savedListPicker = place.id;
  button.title = `Add ${place.name} to a list`;
  button.setAttribute("aria-label", button.title);
  button.append(createSavedIcon("list-plus"));
  button.addEventListener("click", () => {
    void openListPicker(place);
  });

  return button;
};

export const initializeSavedLists = (redraw) => {
  redrawPlaces = redraw;

  const getDialog = (name) =>
    document.querySelector(`[data-saved-list-dialog="${name}"]`);

  document
    .querySelector("[data-new-saved-list]")
    ?.addEventListener("click", () => openListNameDialog());
  document
    .querySelector("[data-rename-saved-list]")
    ?.addEventListener("click", () =>
      openListNameDialog(getChosenList())
    );
  document
    .querySelector("[data-delete-saved-list]")
    ?.addEventListener("click", openDeleteListDialog);

  document
    .querySelectorAll("[data-saved-list-dialog]")
    .forEach((dialog) => {
      dialog
        .querySelector("[data-close-dialog]")
        .addEventListener("click", () => dialog.close());
    });
  getDialog("name")
    ?.querySelector("form")
    .addEventListener("submit", submitListName);
  getDialog("delete")
    ?.querySelector("[data-confirm-delete]")
    .addEventListener("click", deleteChosenList);

  const picker = getDialog("places");

  picker
    ?.querySelector("form")
    .addEventListener("submit", submitListWithPlace);
  picker?.addEventListener("close", () => {
    // Drawn after closing, so the page does not move behind it.
    redrawPlaces();
    (
      document.querySelector(
        `[data-saved-list-picker="${picker.dataset.placeId}"]`
      ) ||
      document.querySelector(
        '[data-saved-list][aria-pressed="true"]'
      )
    )?.focus({ preventScroll: true });
  });
};
