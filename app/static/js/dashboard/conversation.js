// The messages of the chat.

import { SELECTORS } from "./constants.js";
import { selectedLocation } from "./location.js";

const formatMessageTime = (date = new Date()) =>
  new Intl.DateTimeFormat("en-US", {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);

const createMessageAvatar = (role) => {
  const avatar = document.createElement("div");

  avatar.className =
    `message-avatar message-avatar--${role}`;

  if (role === "user") {
    avatar.textContent = "SL";
    avatar.setAttribute(
      "aria-label",
      "Simon Lartey"
    );

    return avatar;
  }

  const logo = document.createElement("img");
  const markShell = document.createElement("span");

  logo.className = "message-avatar-logo";
  logo.src =
    "/static/images/instead-logo.svg";
  logo.alt = "";
  logo.setAttribute("aria-hidden", "true");

  markShell.className = "message-avatar-mark-shell";
  markShell.append(logo);

  avatar.append(markShell);
  avatar.setAttribute("aria-hidden", "true");

  return avatar;
};

const createConversationMessage = ({
  role,
  text,
  pending = false,
}) => {
  const row = document.createElement("div");

  row.className =
    `message-row message-row--${role}`;

  const bubble = document.createElement("article");

  bubble.className =
    `message-bubble message-bubble--${role}`;

  const message = document.createElement("p");
  message.textContent = text;

  // Add a visually hidden sender label for screen readers
  const sender = document.createElement("span");
  sender.className = "sr-only";
  sender.textContent = role === "user" ? "You:" : "Instead:";

  const time = document.createElement("time");
  const now = new Date();

  time.dateTime = now.toISOString();
  time.textContent = formatMessageTime(now);

  bubble.append(sender, message, time);

  if (pending) {
    bubble.dataset.pendingMessage = "";
    bubble.setAttribute("aria-busy", "true");
  }

  const avatar = createMessageAvatar(role);

  if (role === "user") {
    row.append(bubble, avatar);
  } else {
    row.append(avatar, bubble);
  }

  return {
    row,
    bubble,
    message,
  };
};

const scrollConversationToLatest = () => {
  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!conversation) {
    return;
  }

  conversation.lastElementChild?.scrollIntoView({
    behavior: "smooth",
    block: "nearest",
  });
};

export const appendConversationMessage = ({
  role,
  text,
  pending = false,
}) => {
  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!conversation) {
    return null;
  }

  const renderedMessage = createConversationMessage({
    role,
    text,
    pending,
  });

  conversation.append(renderedMessage.row);
  scrollConversationToLatest();

  return renderedMessage;
};

export const updateConversationMessage = (
  renderedMessage,
  text
) => {
  if (!renderedMessage) {
    return;
  }

  renderedMessage.message.textContent = text;
  renderedMessage.bubble.removeAttribute(
    "data-pending-message"
  );
  renderedMessage.bubble.setAttribute(
    "aria-busy",
    "false"
  );

  scrollConversationToLatest();
};

export const buildSearchResultMessage = (
  query,
  resultCount
) => {
  const resultLabel =
    resultCount === 1 ? "place" : "places";

  return (
    `I found ${resultCount} ${resultLabel} matching ` +
    `“${query}” near ${selectedLocation.label}. ` +
    "Here are the local options I found."
  );
};

export const initializeConversation = () => {
  appendConversationMessage({
    role: "assistant",
    text:
      "Hi! Tell me what kind of place, service, food, or activity " +
      `you are looking for near ${selectedLocation.label}.`,
  });
};
