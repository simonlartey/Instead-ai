// Which page of the dashboard is open.

import { SELECTORS } from "./constants.js";
import { hydrateDashboardIcons } from "./dom.js";

export let activeDashboardView = "explore";

// What each view does when somebody opens it.
const viewOpeners = new Map();

export const whenViewOpens = (viewName, open) => {
  viewOpeners.set(viewName, open);
};

export const setDashboardView = (viewName) => {
  const supportedViews = new Set([
    "explore",
    "saved",
    "categories",
    "deals",
    "requests",
  ]);

  activeDashboardView = supportedViews.has(viewName)
    ? viewName
    : "explore";

  const isContentView =
    activeDashboardView !== "explore";

  document
    .querySelectorAll(SELECTORS.dashboardView)
    .forEach((view) => {
      view.hidden =
        view.dataset.dashboardView !==
        activeDashboardView;
    });

  document
    .querySelectorAll(
      SELECTORS.dashboardNavigation
    )
    .forEach((link) => {
      const isActive =
        link.dataset.dashboardNavigation ===
        activeDashboardView;

      link.classList.toggle(
        "sidebar-link--active",
        isActive
      );

      if (isActive) {
        link.setAttribute(
          "aria-current",
          "page"
        );
      } else {
        link.removeAttribute("aria-current");
      }
    });

  document
    .querySelector(SELECTORS.sidebarShell)
    ?.classList.toggle(
      "dashboard-shell--saved-view",
      isContentView
    );

  viewOpeners.get(activeDashboardView)?.();

  hydrateDashboardIcons();
};

export const initializeDashboardNavigation = () => {
  document
    .querySelectorAll(
      SELECTORS.dashboardNavigation
    )
    .forEach((link) => {
      link.addEventListener(
        "click",
        (event) => {
          event.preventDefault();

          setDashboardView(
            link.dataset.dashboardNavigation
          );
        }
      );
    });

  document
    .querySelector(
      SELECTORS.savedPlacesExplore
    )
    ?.addEventListener("click", () => {
      setDashboardView("explore");

      document
        .querySelector(SELECTORS.searchInput)
        ?.focus();
    });
};
