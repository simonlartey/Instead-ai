// Offers for something that the person asked for, and messages about them.

import { requestDemand } from "./demand-api.js";
import { createSavedElement } from "./dom.js";
import { activeDashboardView } from "./views.js";

let latestOffersLoad = 0;

// Sent again after a lost answer, so it never takes a second place.
const claimRequests = new Map();

const showOffersMessage = (text) => {
  document.querySelector("[data-my-offers-message]").textContent = text;
};

const drawOfferCount = (messages) => {
  const count = messages.filter((message) => !message.is_read).length;
  const badge = document.querySelector("[data-offer-count]");

  badge.hidden = count === 0;
  badge.textContent = count > 9 ? "9+" : String(count);
  badge
    .closest("a")
    .setAttribute(
      "aria-label",
      count === 0 ? "My Requests" : `My Requests, ${count} new`
    );
};

const describeOfferPrice = (cents) => {
  if (cents === null) {
    return null;
  }

  return cents === 0
    ? "Free"
    : `$${(cents / 100).toFixed(2).replace(/\.00$/, "")}`;
};

const describeMoment = (moment, timeZone) =>
  new Date(moment).toLocaleString(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  });

const createOfferButton = (offer, label, change) => {
  const button = createSavedElement("button", "", label);

  button.type = "button";
  button.dataset.offer = offer.id;
  button.setAttribute("aria-label", `${label}: ${offer.title}`);
  button.addEventListener("click", () => change(offer, button));

  return button;
};

const addClaim = (offer, item, text) => {
  const { claim } = offer;

  if (claim) {
    // It worked, even if the answer was lost. The next one is another.
    claimRequests.delete(offer.id);
  }

  if (claim?.state === "redeemed") {
    text.append(createSavedElement("p", "", "You used this offer."));
  } else if (claim) {
    const until = describeMoment(claim.expires_at, offer.time_zone);

    text.append(
      createSavedElement(
        "p",
        "requests-place",
        `Your place is kept until ${until}.`
      )
    );

    const actions = createSavedElement("div", "requests-actions");

    actions.append(
      createOfferButton(offer, "Show my code", showPlaceCode),
      createOfferButton(offer, "Give it back", givePlaceBack)
    );
    item.append(actions);
  } else if (offer.is_full) {
    text.append(
      createSavedElement(
        "p",
        "",
        "All places are taken. Look again later, somebody may give one back."
      )
    );
  } else {
    item.append(createOfferButton(offer, "Claim a place", claimPlace));
  }
};

const createOfferItem = (offer, isNew) => {
  const item = createSavedElement("li", "requests-item");
  const text = document.createElement("div");
  // A plain date, so it is the same day everywhere.
  const lastDay =
    offer.last_day &&
    new Date(`${offer.last_day}T00:00:00Z`).toLocaleDateString(undefined, {
      month: "long",
      day: "numeric",
      timeZone: "UTC",
    });
  const facts = [
    offer.business,
    describeOfferPrice(offer.price_cents),
    lastDay ? `Until ${lastDay}` : "Not decided yet",
    offer.is_synthetic && "Invented offer",
  ].filter(Boolean);

  text.append(createSavedElement("strong", "", offer.title));

  if (isNew) {
    text.append(" ", createSavedElement("span", "requests-new", "New"));
  }

  text.append(
    createSavedElement("p", "", offer.details),
    createSavedElement("p", "", facts.join(" · "))
  );
  item.append(text);

  if (!offer.is_published) {
    if (offer.said_yes) {
      text.append(
        createSavedElement(
          "p",
          "",
          "You would want this. It doesn’t reserve anything."
        )
      );
    }

    item.append(
      createOfferButton(
        offer,
        offer.said_yes ? "Take it back" : "I would want this",
        changeInterest
      )
    );

    return item;
  }

  if (!offer.is_synthetic) {
    const link = createSavedElement("a", "requests-link", "Show on a map");

    link.href =
      "https://www.google.com/maps/search/?api=1&query=" +
      `${offer.latitude},${offer.longitude}`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    text.append(link);
  }

  addClaim(offer, item, text);

  return item;
};

// For the people of a business, about their own offer.
const createReadyItem = (message) => {
  const item = createSavedElement("li", "requests-item");
  const text = document.createElement("div");
  const link = createSavedElement("a", "requests-map", "Open it");

  text.append(
    createSavedElement("strong", "", "Enough people want your offer"),
    createSavedElement(
      "p",
      "",
      `${message.title} · ${message.business} · You can publish it now.`
    )
  );
  link.href = `/business/${message.business_id}/offers`;
  item.append(text, link);

  return item;
};

export const renderMyOffers = async () => {
  const load = ++latestOffersLoad;

  try {
    const [{ offers }, { messages }] = await Promise.all([
      requestDemand("/me/offers"),
      requestDemand("/me/messages"),
    ]);

    // An older answer must not replace a newer one.
    if (load !== latestOffersLoad) {
      return;
    }

    const unread = messages.filter((message) => !message.is_read);
    const news = new Set(unread.map((message) => message.offer_id));
    const ready = messages.filter((message) => message.kind === "ready");

    document
      .querySelector("[data-my-offers-list]")
      .replaceChildren(
        ...ready.map(createReadyItem),
        ...offers.map((offer) => createOfferItem(offer, news.has(offer.id)))
      );
    document.querySelector("[data-my-offers-empty]").hidden =
      offers.length + ready.length > 0;
    drawOfferCount(messages);

    if (unread.length > 0) {
      await requestDemand("/me/messages/read", "POST", {
        up_to: Math.max(...unread.map((message) => message.id)),
      });
      drawOfferCount([]);
    }
  } catch (error) {
    console.warn(error);
    showOffersMessage("Offers could not be loaded. Open this page again.");
  }
};

const changeOffer = async (offer, button, send, done) => {
  button.disabled = true;

  try {
    await send();
    showOffersMessage(done);
  } catch (error) {
    console.warn(error);
    showOffersMessage(
      error.userMessage && error.status === 409
        ? error.userMessage
        : "This didn’t work. The offer may be over."
    );
  }

  // Also after an error, because somebody else may have been first.
  await renderMyOffers();
  button.disabled = false;
  // The button was drawn again, so a keyboard goes on from the new one.
  (
    document.querySelector(`[data-offer="${offer.id}"]`) ??
    document.querySelector("[data-my-offers-title]")
  ).focus();
};

const changeInterest = (offer, button) =>
  changeOffer(
    offer,
    button,
    () =>
      requestDemand(
        `/me/offers/${offer.id}/interest`,
        offer.said_yes ? "DELETE" : "PUT"
      ),
    offer.said_yes
      ? "You took it back."
      : "Thanks! The business sees only how many people want it."
  );

const claimPlace = (offer, button) =>
  changeOffer(
    offer,
    button,
    async () => {
      if (!claimRequests.has(offer.id)) {
        claimRequests.set(offer.id, crypto.randomUUID());
      }

      await requestDemand(`/me/offers/${offer.id}/claims`, "POST", {
        request_id: claimRequests.get(offer.id),
      });
    },
    "You have a place. Give it back if you can’t come."
  );

// Each time a new one, because the server keeps only a hash of it.
const showPlaceCode = async (offer, button) => {
  button.disabled = true;

  try {
    const { code } = await requestDemand(
      `/me/claims/${offer.claim.id}/code`,
      "POST"
    );
    const text = button.closest("li").querySelector("div");
    const shown =
      text.querySelector("[data-offer-code]") ??
      createSavedElement("p", "requests-code");

    shown.dataset.offerCode = "";
    shown.tabIndex = -1;
    shown.replaceChildren(
      createSavedElement("strong", "", code),
      " Show this at the counter. It works once, and a new code replaces it."
    );
    text.append(shown);
    shown.focus();
    button.disabled = false;
  } catch (error) {
    console.warn(error);
    showOffersMessage(
      error.status === 409
        ? error.userMessage
        : "The code could not be made. Try again."
    );
    await renderMyOffers();
  }
};

const givePlaceBack = (offer, button) =>
  changeOffer(
    offer,
    button,
    () => requestDemand(`/me/claims/${offer.claim.id}/cancel`, "POST"),
    "Somebody else can have your place now."
  );

const changeOfferMessages = async (event) => {
  const input = event.currentTarget;
  const wanted = input.checked;

  input.disabled = true;

  try {
    await requestDemand("/me/messages/agreement", "PUT", { allowed: wanted });
    showOffersMessage(
      wanted
        ? "You will see here when there is something new."
        : "Messages are off, and yours are deleted."
    );
  } catch (error) {
    console.warn(error);
    input.checked = !wanted;
    showOffersMessage("The setting was not changed. Try again.");
  }

  input.disabled = false;
  input.focus();
};

export const initializeMyOffers = () => {
  document
    .querySelector("[data-offer-messages]")
    ?.addEventListener("change", changeOfferMessages);

  // The number in the menu, before the page is opened.
  if (activeDashboardView !== "requests") {
    requestDemand("/me/messages")
      .then(({ messages }) => drawOfferCount(messages))
      .catch((error) => console.warn(error));
  }
};
