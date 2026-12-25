// The menu and the panel, which slide over the page on a phone.

import { SELECTORS } from "./constants.js";
import { hydrateDashboardIcons } from "./dom.js";

export const initializeSidebarToggle = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const toggle = document.querySelector(
    SELECTORS.sidebarToggle
  );
  const icon = document.querySelector(
    SELECTORS.sidebarToggleIcon
  );

  if (!shell || !toggle || !icon) {
    return;
  }

  const syncSidebarToggleState = () => {
    const isCollapsed = shell.classList.contains(
      "dashboard-shell--sidebar-collapsed"
    );

    toggle.setAttribute(
      "aria-label",
      isCollapsed
        ? "Expand sidebar"
        : "Collapse sidebar"
    );

    toggle.setAttribute(
      "aria-expanded",
      String(!isCollapsed)
    );

    icon.setAttribute(
      "data-lucide",
      isCollapsed
        ? "chevrons-right"
        : "chevrons-left"
    );

    hydrateDashboardIcons();
  };

  toggle.addEventListener("click", () => {
    shell.classList.toggle(
      "dashboard-shell--sidebar-collapsed"
    );

    syncSidebarToggleState();
  });

  syncSidebarToggleState();
};

const FOCUSABLE_SELECTOR = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

const getFocusableElements = (container) =>
  Array.from(
    container.querySelectorAll(FOCUSABLE_SELECTOR)
  ).filter(
    (element) =>
      !element.closest(
        "[hidden], [aria-hidden='true'], [inert]"
      )
  );

const trapFocusWithin = (event, container) => {
  if (event.key !== "Tab") {
    return;
  }

  const focusableElements =
    getFocusableElements(container);

  if (focusableElements.length === 0) {
    event.preventDefault();
    return;
  }

  const firstElement = focusableElements[0];
  const lastElement =
    focusableElements[
      focusableElements.length - 1
    ];

  if (
    event.shiftKey &&
    document.activeElement === firstElement
  ) {
    event.preventDefault();
    lastElement.focus();
    return;
  }

  if (
    !event.shiftKey &&
    document.activeElement === lastElement
  ) {
    event.preventDefault();
    firstElement.focus();
  }
};

const setDrawerAccessibility = (
  drawer,
  isAvailable
) => {
  drawer.inert = !isAvailable;

  if (isAvailable) {
    drawer.removeAttribute("aria-hidden");
    return;
  }

  drawer.setAttribute("aria-hidden", "true");
};

export const syncMobileDrawerAccessibility = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const sidebar = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const inspector = document.querySelector(
    SELECTORS.dashboardInspector
  );

  if (!shell || !sidebar || !inspector) {
    return;
  }

  const sidebarIsMobile =
    window.innerWidth <= 760;
  const inspectorIsMobile =
    window.innerWidth <= 900;

  setDrawerAccessibility(
    sidebar,
    !sidebarIsMobile ||
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
  );

  setDrawerAccessibility(
    inspector,
    !inspectorIsMobile ||
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
  );
};

const updateBodyScrollLock = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );

  if (!shell) {
    return;
  }

  const hasOpenOverlay =
    shell.classList.contains(
      "dashboard-shell--mobile-sidebar-open"
    ) ||
    shell.classList.contains(
      "dashboard-shell--mobile-inspector-open"
    );

  document.body.style.overflow = hasOpenOverlay
    ? "hidden"
    : "";
};

const setMobileSidebarOpen = (isOpen, restoreFocus = false) => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const sidebar = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const toggle = document.querySelector(
    SELECTORS.mobileSidebarToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.sidebarBackdrop
  );

  if (!shell || !sidebar || !toggle || !backdrop) {
    return;
  }

  shell.classList.toggle(
    "dashboard-shell--mobile-sidebar-open",
    isOpen
  );

  toggle.setAttribute(
    "aria-expanded",
    String(isOpen)
  );

  toggle.setAttribute(
    "aria-label",
    isOpen
      ? "Close navigation"
      : "Open navigation"
  );

  backdrop.hidden = !isOpen;

  syncMobileDrawerAccessibility();

  if (isOpen) {
    const firstFocusable =
      getFocusableElements(sidebar)[0];

    firstFocusable?.focus();
  } else if (restoreFocus) {
    toggle.focus();
  }

  updateBodyScrollLock();
};

const setMobileInspectorOpen = (isOpen, restoreFocus = false) => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const inspector = document.querySelector(
    SELECTORS.dashboardInspector
  );
  const toggle = document.querySelector(
    SELECTORS.mobileInspectorToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.inspectorBackdrop
  );
  const closeButton = document.querySelector(
    SELECTORS.mobileInspectorClose
  );

  if (!shell || !inspector || !toggle || !backdrop) {
    return;
  }

  if (isOpen) {
    setMobileSidebarOpen(false);
  }

  shell.classList.toggle(
    "dashboard-shell--mobile-inspector-open",
    isOpen
  );

  toggle.setAttribute(
    "aria-expanded",
    String(isOpen)
  );

  toggle.setAttribute(
    "aria-label",
    isOpen
      ? "Close map and place details"
      : "Open map and place details"
  );

  backdrop.hidden = !isOpen;

  syncMobileDrawerAccessibility();

  if (isOpen) {
    closeButton?.focus();
  } else if (restoreFocus) {
    toggle.focus();
  }

  updateBodyScrollLock();
};

export const initializeMobileSidebar = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const drawer = document.querySelector(
    SELECTORS.dashboardSidebar
  );
  const toggle = document.querySelector(
    SELECTORS.mobileSidebarToggle
  );
  const backdrop = document.querySelector(
    SELECTORS.sidebarBackdrop
  );

  if (!shell || !drawer || !toggle || !backdrop) {
    return;
  }

  toggle.addEventListener("click", () => {
    const isOpen = shell.classList.contains(
      "dashboard-shell--mobile-sidebar-open"
    );

    setMobileSidebarOpen(!isOpen);
  });

  backdrop.addEventListener("click", () => {
    setMobileSidebarOpen(false, true);
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Tab" &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      trapFocusWithin(event, drawer);
    }

    if (
      event.key === "Escape" &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      setMobileSidebarOpen(false, true);
    }
  });

  window.addEventListener("resize", () => {
    if (
      window.innerWidth > 760 &&
      shell.classList.contains(
        "dashboard-shell--mobile-sidebar-open"
      )
    ) {
      setMobileSidebarOpen(false);
    }

    syncMobileDrawerAccessibility();
  });
};

export const initializeMobileInspector = () => {
  const shell = document.querySelector(
    SELECTORS.sidebarShell
  );
  const drawer = document.querySelector(
    SELECTORS.dashboardInspector
  );
  const toggle = document.querySelector(
    SELECTORS.mobileInspectorToggle
  );
  const closeButton = document.querySelector(
    SELECTORS.mobileInspectorClose
  );
  const backdrop = document.querySelector(
    SELECTORS.inspectorBackdrop
  );

  if (
    !shell ||
    !drawer ||
    !toggle ||
    !closeButton ||
    !backdrop
  ) {
    return;
  }

  toggle.addEventListener("click", () => {
    const isOpen = shell.classList.contains(
      "dashboard-shell--mobile-inspector-open"
    );

    setMobileInspectorOpen(!isOpen);
  });

  closeButton.addEventListener("click", () => {
    setMobileInspectorOpen(false, true);
  });

  backdrop.addEventListener("click", () => {
    setMobileInspectorOpen(false, true);
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Tab" &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      trapFocusWithin(event, drawer);
    }

    if (
      event.key === "Escape" &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      setMobileInspectorOpen(false, true);
    }
  });

  window.addEventListener("resize", () => {
    if (
      window.innerWidth > 900 &&
      shell.classList.contains(
        "dashboard-shell--mobile-inspector-open"
      )
    ) {
      setMobileInspectorOpen(false);
    }

    syncMobileDrawerAccessibility();
  });
};
