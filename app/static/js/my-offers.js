// Offers for something that the person asked for, and messages about them.

let latestOffersLoad = 0;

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
    const button = createSavedElement(
      "button",
      "",
      offer.said_yes ? "Take it back" : "I would want this"
    );

    if (offer.said_yes) {
      text.append(
        createSavedElement(
          "p",
          "",
          "You would want this. It doesn’t reserve anything."
        )
      );
    }

    button.type = "button";
    button.dataset.offer = offer.id;
    button.setAttribute(
      "aria-label",
      `${button.textContent}: ${offer.title}`
    );
    button.addEventListener("click", () => changeInterest(offer, button));
    item.append(button);
  } else if (!offer.is_synthetic) {
    const link = createSavedElement("a", "requests-map", "Show on a map");

    link.href =
      "https://www.google.com/maps/search/?api=1&query=" +
      `${offer.latitude},${offer.longitude}`;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    item.append(link);
  }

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

const renderMyOffers = async () => {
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

const changeInterest = async (offer, button) => {
  button.disabled = true;

  try {
    await requestDemand(
      `/me/offers/${offer.id}/interest`,
      offer.said_yes ? "DELETE" : "PUT"
    );
    showOffersMessage(
      offer.said_yes
        ? "You took it back."
        : "Thanks! The business sees only how many people want it."
    );
    await renderMyOffers();
    // The button was drawn again, so a keyboard goes on from the new one.
    document.querySelector(`[data-offer="${offer.id}"]`)?.focus();
  } catch (error) {
    console.warn(error);
    button.disabled = false;
    showOffersMessage("This didn’t work. The offer may be over.");
  }
};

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

const initializeMyOffers = () => {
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
