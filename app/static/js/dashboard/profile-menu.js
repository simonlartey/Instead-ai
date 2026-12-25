// The menu under the name.

import { SELECTORS } from "./constants.js";

export const initializeProfileMenu = () => {
  const menu = document.querySelector(
    SELECTORS.profileMenu
  );

  const trigger = document.querySelector(
    SELECTORS.profileMenuTrigger
  );

  const popover = document.querySelector(
    SELECTORS.profileMenuPopover
  );

  if (!menu || !trigger || !popover) {
    return;
  }

  const setMenuOpen = (isOpen) => {
    trigger.setAttribute(
      "aria-expanded",
      String(isOpen)
    );

    popover.hidden = !isOpen;
  };

  trigger.addEventListener("click", () => {
    const isOpen =
      trigger.getAttribute("aria-expanded") ===
      "true";

    setMenuOpen(!isOpen);
  });

  document.addEventListener("click", (event) => {
    if (
      event.target instanceof Node &&
      !menu.contains(event.target)
    ) {
      setMenuOpen(false);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape" || popover.hidden) {
      return;
    }

    setMenuOpen(false);
    trigger.focus();
  });
};
