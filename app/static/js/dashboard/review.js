// The page where an administrator reviews deals and tips.

import { SELECTORS } from "./constants.js";
import {
  createExternalDealLink,
  formatStudentDealCategory,
  reloadStudentDeals,
} from "./deals.js";
import { hydrateDashboardIcons } from "./dom.js";
import { getSelectedPlace } from "./places.js";

const PENDING_DEALS_ENDPOINT =
  "/api/v1/admin/deals/pending";

const DEAL_MODERATION_ENDPOINT =
  "/api/v1/admin/deals";
const pendingReviewCounts = { deals: 0, tips: 0 };

const formatDealReviewDate = (value) => {
  if (!value) {
    return "Not provided";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Unavailable";
  }

  return date.toLocaleString(
    undefined,
    {
      dateStyle: "medium",
      timeStyle: "short",
    }
  );
};

const setDealReviewCount = (count, kind = "deals") => {
  pendingReviewCounts[kind] = count;

  const total =
    pendingReviewCounts.deals + pendingReviewCounts.tips;
  const countElement = document.querySelector(
    SELECTORS.dealReviewCount
  );

  if (!countElement) {
    return;
  }

  countElement.textContent = String(total);
  countElement.hidden = total === 0;
};

const setDealReviewState = ({
  title,
  message,
  hidden = false,
  isError = false,
  icon = "loader-circle",
}) => {
  const state = document.querySelector(
    SELECTORS.dealReviewState
  );

  const titleElement = document.querySelector(
    SELECTORS.dealReviewStateTitle
  );

  const messageElement = document.querySelector(
    SELECTORS.dealReviewStateMessage
  );

  if (!state || !titleElement || !messageElement) {
    return;
  }

  state.hidden = hidden;

  state.classList.toggle(
    "deal-review-state--error",
    isError
  );

  titleElement.textContent = title;
  messageElement.textContent = message;

  const iconElement = state.querySelector(
    "[data-lucide]"
  );

  if (iconElement) {
    iconElement.setAttribute(
      "data-lucide",
      icon
    );
  }

  hydrateDashboardIcons();
};

const createDealReviewDetail = ({
  label,
  value,
  wide = false,
  url = null,
  linkLabel = "Open link",
}) => {
  const detail = document.createElement("div");

  detail.className = "deal-review-detail";

  if (wide) {
    detail.classList.add(
      "deal-review-detail--wide"
    );
  }

  const labelElement =
    document.createElement("span");

  labelElement.className =
    "deal-review-detail-label";

  labelElement.textContent = label;

  const valueElement =
    document.createElement("div");

  valueElement.className =
    "deal-review-detail-value";

  if (url) {
    const link = createExternalDealLink({
      url,
      label: linkLabel,
      className: "deal-review-link",
    });

    if (link) {
      valueElement.append(link);
    } else {
      valueElement.textContent =
        "Not provided";
    }
  } else {
    valueElement.textContent =
      value || "Not provided";
  }

  detail.append(
    labelElement,
    valueElement
  );

  return detail;
};

const moderateStudentDeal = async ({
  dealId,
  action,
  card,
  placeId = null,
}) => {
  card.classList.add(
    "deal-review-card--processing"
  );

  try {
    const response = await fetch(
      `${DEAL_MODERATION_ENDPOINT}/${dealId}/${action}`,
      {
        method: "POST",
        headers: {
          Accept: "application/json",
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ place_id: placeId }),
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data?.error?.message ||
        "The deal could not be reviewed."
      );
    }

    card.remove();

    const list = document.querySelector(
      SELECTORS.dealReviewList
    );

    const remainingCount =
      list?.children.length || 0;

    setDealReviewCount(remainingCount);

    if (remainingCount === 0) {
      if (list) {
        list.hidden = true;
      }

      setDealReviewState({
        title: "No submissions awaiting review",
        message:
          "New business submissions will appear here.",
        icon: "clipboard-check",
      });
    }

    reloadStudentDeals();
  } catch (error) {
    card.classList.remove(
      "deal-review-card--processing"
    );

    window.alert(
      error instanceof Error
        ? error.message
        : "The deal could not be reviewed."
    );
  }
};

// Lets the reviewer attach the place that is open in Explore.
const createDealPlacePicker = () => {
  const detail = createDealReviewDetail({
    label: "Show on a place (optional)",
    value: "No place chosen",
    wide: true,
  });
  const value = detail.querySelector(
    ".deal-review-detail-value"
  );
  const button = document.createElement("button");

  button.type = "button";
  button.className = "deal-place-button";
  button.textContent = "Use selected place";
  detail.append(button);

  button.addEventListener("click", () => {
    if (detail.dataset.placeId) {
      delete detail.dataset.placeId;
      value.textContent = "No place chosen";
      button.textContent = "Use selected place";
      return;
    }

    const place = getSelectedPlace();

    if (!place) {
      value.textContent =
        "Search in Explore and open a place first.";
      return;
    }

    detail.dataset.placeId = place.id;
    value.textContent = [place.name, place.address]
      .filter(Boolean)
      .join(" · ");
    button.textContent = "Clear place";
  });

  return detail;
};

const createDealReviewCard = (deal) => {
  const card = document.createElement("article");

  card.className = "deal-review-card";

  const header = document.createElement("header");

  header.className =
    "deal-review-card-header";

  const heading =
    document.createElement("div");

  heading.className =
    "deal-review-card-heading";

  const title = document.createElement("h3");

  title.textContent =
    deal.title || "Untitled deal";

  const business =
    document.createElement("p");

  business.className =
    "deal-review-card-business";

  business.textContent = [
    deal.business_name,
    deal.business_email,
  ]
    .filter(Boolean)
    .join(" · ");

  heading.append(title, business);

  const discount =
    document.createElement("div");

  discount.className =
    "deal-review-discount";

  discount.textContent =
    deal.discount_text || "Student offer";

  header.append(heading, discount);

  const details =
    document.createElement("div");

  details.className = "deal-review-details";

  details.append(
    createDealReviewDetail({
      label: "Category",
      value: formatStudentDealCategory(
        deal.category
      ),
    }),
    createDealReviewDetail({
      label: "Location",
      value: deal.location_name,
    }),
    createDealReviewDetail({
      label: "Promo code",
      value: deal.promo_code,
    }),
    createDealReviewDetail({
      label: "Expiration",
      value: formatDealReviewDate(
        deal.expires_at
      ),
    }),
    createDealReviewDetail({
      label: "Business website or profile",
      url: deal.business_url,
      linkLabel: "Open business page",
      wide: true,
    }),
    createDealReviewDetail({
      label: "Deal or redemption page",
      url: deal.deal_url,
      linkLabel: "Open deal page",
      wide: true,
    }),
    createDealReviewDetail({
      label: "Description",
      value: deal.description,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Redemption instructions",
      value: deal.redemption_instructions,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Terms",
      value: deal.terms,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Submitted",
      value: formatDealReviewDate(
        deal.created_at
      ),
      wide: true,
    })
  );

  const placePicker = createDealPlacePicker();
  details.append(placePicker);

  const actions =
    document.createElement("footer");

  actions.className = "deal-review-actions";

  const rejectButton =
    document.createElement("button");

  rejectButton.type = "button";
  rejectButton.className =
    "deal-review-reject";

  rejectButton.innerHTML = `
    <span
      aria-hidden="true"
      data-lucide="x"
    ></span>
    Reject
  `;

  const approveButton =
    document.createElement("button");

  approveButton.type = "button";
  approveButton.className =
    "deal-review-approve";

  approveButton.innerHTML = `
    <span
      aria-hidden="true"
      data-lucide="check"
    ></span>
    Approve
  `;

  rejectButton.addEventListener(
    "click",
    () => {
      void moderateStudentDeal({
        dealId: deal.id,
        action: "reject",
        card,
      });
    }
  );

  approveButton.addEventListener(
    "click",
    () => {
      void moderateStudentDeal({
        dealId: deal.id,
        action: "approve",
        card,
        placeId: placePicker.dataset.placeId || null,
      });
    }
  );

  actions.append(
    rejectButton,
    approveButton
  );

  card.append(
    header,
    details,
    actions
  );

  return card;
};

const loadPendingDealReviews = async () => {
  const list = document.querySelector(
    SELECTORS.dealReviewList
  );

  if (!list) {
    return;
  }

  list.hidden = true;
  list.replaceChildren();

  setDealReviewState({
    title: "Loading submissions",
    message:
      "Checking for deals awaiting review.",
    icon: "loader-circle",
  });

  try {
    const response = await fetch(
      PENDING_DEALS_ENDPOINT,
      {
        headers: {
          Accept: "application/json",
        },
      }
    );

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data?.error?.message ||
        "Pending deals could not be loaded."
      );
    }

    const deals = Array.isArray(data.deals)
      ? data.deals
      : [];

    setDealReviewCount(deals.length);

    if (deals.length === 0) {
      setDealReviewState({
        title: "No submissions awaiting review",
        message:
          "New business submissions will appear here.",
        icon: "clipboard-check",
      });

      return;
    }

    list.replaceChildren(
      ...deals.map(createDealReviewCard)
    );

    list.hidden = false;

    setDealReviewState({
      title: "",
      message: "",
      hidden: true,
    });

    hydrateDashboardIcons();
  } catch (error) {
    setDealReviewState({
      title: "Review queue unavailable",
      message:
        error instanceof Error
          ? error.message
          : "Pending deals could not be loaded.",
      isError: true,
      icon: "circle-alert",
    });
  }
};

const showPendingTips = (cards) => {
  const list = document.querySelector("[data-tip-review-list]");

  list.replaceChildren(...cards);
  list.hidden = cards.length === 0;
  document.querySelector(
    "[data-tip-review-message]"
  ).textContent =
    cards.length === 0 ? "No tips awaiting review." : "";
  setDealReviewCount(cards.length, "tips");
};

const moderateTip = async (tipId, action, card) => {
  card.classList.add("deal-review-card--processing");

  try {
    const response = await fetch(
      `/api/v1/admin/tips/${tipId}/${action}`,
      { method: "POST" }
    );
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error?.message);
    }

    showPendingTips(
      [...card.parentElement.children].filter(
        (other) => other !== card
      )
    );
  } catch (error) {
    card.classList.remove("deal-review-card--processing");
    window.alert(
      error.message || "The tip could not be reviewed."
    );
  }
};

const createTipReviewCard = (tip) => {
  const card = document.createElement("article");
  card.className = "deal-review-card";

  const details = document.createElement("div");
  details.className = "deal-review-details";

  const placeUrl = new URL(
    "https://www.google.com/maps/search/?api=1"
  );
  placeUrl.searchParams.set("query", tip.place_name || "Place");
  placeUrl.searchParams.set("query_place_id", tip.place_id);

  details.append(
    createDealReviewDetail({
      label: "Tip",
      value: tip.text,
      wide: true,
    }),
    createDealReviewDetail({
      label: "Place",
      value: tip.place_name || "Name unavailable",
    }),
    createDealReviewDetail({
      label: "Check the place",
      url: placeUrl.href,
      linkLabel: "Open in Google Maps",
    }),
    createDealReviewDetail({
      label: "Submitted",
      value: formatDealReviewDate(tip.created_at),
      wide: true,
    })
  );

  const actions = document.createElement("footer");
  actions.className = "deal-review-actions";

  [
    ["Reject", "reject"],
    ["Approve", "approve"],
  ].forEach(([label, action]) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `deal-review-${action}`;
    button.textContent = label;
    button.addEventListener("click", () => {
      void moderateTip(tip.id, action, card);
    });
    actions.append(button);
  });

  card.append(details, actions);

  return card;
};

const loadPendingTips = async () => {
  const message = document.querySelector(
    "[data-tip-review-message]"
  );

  message.textContent = "Loading tips…";

  try {
    const response = await fetch("/api/v1/admin/tips/pending");

    if (!response.ok) {
      throw new Error("Pending tips could not be loaded.");
    }

    const data = await response.json();

    showPendingTips(data.tips.map(createTipReviewCard));
    hydrateDashboardIcons();
  } catch (error) {
    console.warn(error);
    message.textContent = "Pending tips could not be loaded.";
  }
};

const openDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = false;

  document.body.classList.add(
    "deal-submission-open"
  );

  void loadPendingDealReviews();
  void loadPendingTips();
};

const closeDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  overlay.hidden = true;

  document.body.classList.remove(
    "deal-submission-open"
  );

  document
    .querySelector(
      SELECTORS.openDealReview
    )
    ?.focus();
};

export const initializeDealReview = () => {
  const overlay = document.querySelector(
    SELECTORS.dealReviewOverlay
  );

  if (!overlay) {
    return;
  }

  document
    .querySelector(
      SELECTORS.openDealReview
    )
    ?.addEventListener(
      "click",
      openDealReview
    );

  document
    .querySelector(
      SELECTORS.closeDealReview
    )
    ?.addEventListener(
      "click",
      closeDealReview
    );

  overlay.addEventListener(
    "click",
    (event) => {
      if (event.target === overlay) {
        closeDealReview();
      }
    }
  );

  document.addEventListener(
    "keydown",
    (event) => {
      if (
        event.key === "Escape" &&
        !overlay.hidden
      ) {
        closeDealReview();
      }
    }
  );

  void loadPendingDealReviews();
  void loadPendingTips();
};
