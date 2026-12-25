// Requests for things that are hard to find nearby, and the question
// after a search. Every value comes from the choices in the form.

const KILOMETERS_PER_MILE = 1.609344;

const REQUEST_STATUS_LABELS = {
  cancelled: "Cancelled",
  ended: "Ended after 30 days",
};

let demandAreas = null;
let demandAreasRequest = null;
let feedbackSessionId = null;
let latestRequestsLoad = 0;

const answeredSearches = new Set();

const requestDemand = async (path, method = "GET", body = undefined) => {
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

const loadDemandAreas = () => {
  demandAreasRequest ||= requestDemand("/communities")
    .then(({ communities }) => {
      demandAreas = communities;
    })
    .catch((error) => {
      // Allow another attempt.
      demandAreasRequest = null;
      throw error;
    });

  return demandAreasRequest;
};

// The area is chosen here, so the location is not sent.
const getDemandArea = () =>
  (demandAreas ?? [])
    .map((area) => ({
      ...area,
      distance:
        getMilesBetween(selectedLocation, area) * KILOMETERS_PER_MILE,
    }))
    .filter((area) => area.distance <= area.radius_km)
    .sort((first, second) => first.distance - second.distance)[0];

const showRequestsMessage = (text) => {
  document.querySelector("[data-requests-message]").textContent = text;
};

const drawDemandArea = () => {
  const area = getDemandArea();
  const notice = document.querySelector("[data-requests-area]");

  document.querySelector("[data-request-form]").hidden = !area;

  if (!area) {
    notice.textContent =
      `Requests are not available near ${selectedLocation.label} yet. ` +
      "You can choose another location at the top.";
    return;
  }

  notice.textContent = `Your request is for ${area.name}.`;
  document.querySelector("[data-minimum-group]").textContent =
    area.minimum_group_size;
};

const getChoiceLabel = (name, value) =>
  document
    .querySelector(
      `[data-request-form] select[name="${name}"] ` +
        `option[value="${value}"]`
    )
    ?.textContent.trim() ?? value;

const getNeedLabel = (need) =>
  document
    .querySelector(`[data-request-form] input[value="${need}"]`)
    ?.closest("label")
    .textContent.trim() ?? need;

const createRequestItem = (request) => {
  const item = createSavedElement("li", "requests-item");
  const text = document.createElement("div");
  const title = getChoiceLabel("category", request.category);
  const details = [
    request.budget_cents &&
      getChoiceLabel("budget_cents", request.budget_cents),
    request.time_window &&
      getChoiceLabel("time_window", request.time_window),
    ...request.needs.map(getNeedLabel),
  ].filter(Boolean);
  const isOpen = request.status === "open";
  const state = isOpen
    ? request.is_shared
      ? "Counts in local demand"
      : "Not counted in local demand"
    : REQUEST_STATUS_LABELS[request.status];
  const date = new Date(request.created_at).toLocaleDateString(
    undefined,
    { month: "short", day: "numeric" }
  );

  text.append(
    createSavedElement("strong", "", title),
    ...(details.length
      ? [createSavedElement("p", "", details.join(" · "))]
      : []),
    createSavedElement("p", "", `${request.community} · ${date} · ${state}`)
  );
  item.append(text);

  if (isOpen) {
    const button = createSavedElement("button", "", "Cancel");

    button.type = "button";
    button.setAttribute("aria-label", `Cancel request: ${title}`);
    button.addEventListener("click", () =>
      cancelRequest(request.id, button)
    );
    item.append(button);
  }

  return item;
};

const loadRequests = async () => {
  const load = ++latestRequestsLoad;
  const { requests } = await requestDemand("/me/needs");

  // An older answer must not replace a newer one.
  if (load !== latestRequestsLoad) {
    return;
  }

  document.querySelector("[data-requests-list-title]").hidden =
    requests.length === 0;
  document
    .querySelector("[data-requests-list]")
    .replaceChildren(...requests.map(createRequestItem));
};

const renderRequestsView = async () => {
  void renderMyOffers();

  try {
    await Promise.all([loadDemandAreas().then(drawDemandArea), loadRequests()]);
  } catch (error) {
    console.warn(error);
    showRequestsMessage(
      "Your requests could not be loaded. Please open this page again."
    );
  }
};

const cancelRequest = async (requestId, button) => {
  button.disabled = true;

  try {
    await requestDemand(`/me/needs/${requestId}/cancel`, "POST");
    await loadRequests();
    void renderMyOffers();
    showRequestsMessage("Request cancelled.");
    document.querySelector("[data-request-form] select")?.focus();
  } catch (error) {
    console.warn(error);
    button.disabled = false;
    showRequestsMessage(
      error.userMessage ?? "The request was not cancelled. Try again."
    );
  }
};

const saveRequest = async (event) => {
  event.preventDefault();

  const form = event.currentTarget;
  const button = form.querySelector('[type="submit"]');
  const area = getDemandArea();
  const values = new FormData(form);

  if (!area) {
    drawDemandArea();
    return;
  }

  button.disabled = true;

  try {
    const { request } = await requestDemand("/needs", "POST", {
      community_id: area.id,
      category: values.get("category"),
      budget_cents: Number(values.get("budget_cents")) || null,
      time_window: values.get("time_window") || null,
      needs: values.getAll("needs"),
    });

    form.reset();
    showRequestsMessage(
      request.is_shared
        ? "Request saved. It counts in local demand."
        : "Request saved. Only you can see it, and it is not counted."
    );
    await loadRequests();
    void renderMyOffers();
  } catch (error) {
    console.warn(error);
    showRequestsMessage(
      error.userMessage ?? "The request was not saved. Try again."
    );
  } finally {
    button.disabled = false;
  }
};

const changeDemandSharing = async (event) => {
  const switches = document.querySelectorAll("[data-demand-sharing]");
  const wanted = event.currentTarget.checked;
  const setSwitches = (isOn, isBusy) =>
    switches.forEach((input) => {
      input.checked = isOn;
      // form.reset() goes back to this.
      input.defaultChecked = isOn;
      input.disabled = isBusy;
    });

  setSwitches(wanted, true);

  try {
    await requestDemand("/me/consents", "PUT", { demand_sharing: wanted });
    setSwitches(wanted, false);
    showRequestsMessage(
      wanted
        ? "Your new searches and requests will count in local demand."
        : "Sharing is off. What you added to local demand is deleted."
    );
    await loadRequests();
  } catch (error) {
    console.warn(error);
    setSwitches(!wanted, false);
    showRequestsMessage("The setting was not changed. Try again.");
  }

  event.target.focus();
};

const showSearchFeedback = async (sessionId) => {
  const feedback = document.querySelector("[data-search-feedback]");

  feedbackSessionId = sessionId;
  feedback.hidden = true;

  if (!sessionId || answeredSearches.has(sessionId)) {
    return;
  }

  try {
    await loadDemandAreas();
  } catch (error) {
    console.warn(error);
    return;
  }

  if (feedbackSessionId !== sessionId || !getDemandArea()) {
    return;
  }

  feedback.querySelector("p").textContent = "Did you find what you need?";
  feedback
    .querySelectorAll("button")
    .forEach((button) => {
      button.hidden = false;
    });
  feedback.hidden = false;
};

const answerSearchFeedback = async (event) => {
  const feedback = document.querySelector("[data-search-feedback]");
  const message = feedback.querySelector("p");
  const buttons = feedback.querySelectorAll("button");
  const isFound = event.currentTarget.dataset.searchFound === "true";
  const sessionId = feedbackSessionId;
  const area = getDemandArea();

  if (!sessionId || !area) {
    return;
  }

  buttons.forEach((button) => {
    button.disabled = true;
  });

  let answer = null;

  try {
    answer = await requestDemand("/search-feedback", "POST", {
      community_id: area.id,
      session_id: sessionId,
      found: isFound,
    });
    answeredSearches.add(sessionId);
  } catch (error) {
    console.warn(error);
  }

  buttons.forEach((button) => {
    button.disabled = false;
  });

  if (sessionId !== feedbackSessionId) {
    return;
  }

  // The form helps even if the answer was not saved.
  if (!isFound) {
    feedback.hidden = answer !== null;
    openRequestForm(answer?.suggestion);
    return;
  }

  message.textContent = !answer
    ? "Your answer was not saved. Please try again."
    : answer.saved
    ? "Thanks! Your answer counts in local demand."
    : "Good to hear! Your answer was not stored.";
  buttons.forEach((button) => {
    button.hidden = answer !== null;
  });
};

const openRequestForm = (suggestion) => {
  const form = document.querySelector("[data-request-form]");

  form.reset();

  if (suggestion) {
    // The person knows better than an unclear search.
    form.elements.category.value =
      suggestion.category === "other" ? "" : suggestion.category;
    form.elements.time_window.value = suggestion.time_window ?? "";
    form
      .querySelectorAll('[name="needs"]')
      .forEach((input) => {
        input.checked = suggestion.needs.includes(input.value);
      });
  }

  setDashboardView("requests");
  drawDemandArea();
  showRequestsMessage("");
  form.elements.category.focus();
};

const initializeRequests = () => {
  document
    .querySelector("[data-request-form]")
    ?.addEventListener("submit", saveRequest);

  document
    .querySelectorAll("[data-demand-sharing]")
    .forEach((input) => {
      input.addEventListener("change", changeDemandSharing);
    });

  document
    .querySelectorAll("[data-search-found]")
    .forEach((button) => {
      button.addEventListener("click", answerSearchFeedback);
    });
};
