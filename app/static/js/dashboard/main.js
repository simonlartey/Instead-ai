// Starts the dashboard. The other modules do not know this one.

import { initializeAccountDeletion } from "./account.js";
import { initializeConversation } from "./conversation.js";
import { initializeDealSubmission } from "./deal-submission.js";
import { initializeStudentDeals, loadStudentDeals } from "./deals.js";
import {
  initializeDiscoveryHub,
  renderDiscoveryHub,
  resetDiscoveryCollections,
  updateDiscoveryLocation,
} from "./discovery.js";
import { hydrateDashboardIcons } from "./dom.js";
import {
  initializeMobileInspector,
  initializeMobileSidebar,
  initializeSidebarToggle,
  syncMobileDrawerAccessibility,
} from "./drawers.js";
import { initializeFilterChips } from "./filters.js";
import { activateInspectorTab, initializeInspectorTabs } from "./inspector.js";
import { updateLocationLabels, whenLocationChanges } from "./location.js";
import { initializeLocationSelector } from "./location-picker.js";
import { moveMapToSelectedLocation } from "./map.js";
import { initializeMyOffers } from "./my-offers.js";
import { initializeProfileMenu } from "./profile-menu.js";
import {
  initializeRequests,
  renderRequestsView,
  showSearchFeedback,
} from "./requests.js";
import {
  initializeInspectorResults,
  initializeRecommendationCards,
  setSearchProgressItemsState,
} from "./results.js";
import { initializeDealReview } from "./review.js";
import { forgetSavedLists } from "./saved-lists.js";
import {
  drawSavedPlaces,
  initializeSavedPlacesView,
  renderSavedPlacesView,
} from "./saved-places.js";
import { initializeSavedPlaces } from "./saved-state.js";
import {
  initializeDashboardSearch,
  initializeNewChat,
  resetSearchComposer,
} from "./search.js";
import { searchState } from "./search-state.js";
import { initializePlaceTipForm } from "./tips.js";
import { initializeSearchTextSharing, initializeUsageCounts } from "./usage.js";
import {
  activeDashboardView,
  initializeDashboardNavigation,
  whenViewOpens,
} from "./views.js";
import { initializeWorkspace } from "./workspace.js";

// The parts do not know each other. What one means for another is here.
const connectParts = () => {
  whenViewOpens("saved", () => void renderSavedPlacesView());
  whenViewOpens("categories", renderDiscoveryHub);
  whenViewOpens("deals", () => void loadStudentDeals());
  whenViewOpens("requests", () => void renderRequestsView());

  whenLocationChanges(() => {
    searchState.sessionId = null;
    searchState.requestId += 1;
    resetSearchComposer();
    updateDiscoveryLocation();
    resetDiscoveryCollections();

    if (activeDashboardView === "categories") {
      renderDiscoveryHub();
    }

    if (activeDashboardView === "saved") {
      drawSavedPlaces();
    }

    if (activeDashboardView === "requests") {
      void renderRequestsView();
    }

    void showSearchFeedback(null);
    moveMapToSelectedLocation();
  });
};

const initializeDashboard = () => {
  connectParts();
  updateLocationLabels();
  initializeLocationSelector();
  initializeConversation();
  initializeProfileMenu();
  initializeWorkspace();
  initializeAccountDeletion();
  setSearchProgressItemsState("ready");
  initializeFilterChips();
  initializeRecommendationCards();
  initializeSavedPlacesView();
  initializeSavedPlaces({
    whenSaved: forgetSavedLists,
    afterwards: () => {
      if (activeDashboardView === "saved") {
        void renderSavedPlacesView();
      }
    },
  });
  initializeUsageCounts();
  initializeSearchTextSharing();
  initializeRequests();
  initializeMyOffers();
  initializePlaceTipForm();
  initializeDashboardNavigation();
  initializeDiscoveryHub();
  initializeStudentDeals();
  initializeDealSubmission();
  initializeDealReview();
  initializeInspectorTabs();
  initializeInspectorResults();
  activateInspectorTab("map");
  initializeSidebarToggle();
  initializeMobileSidebar();
  initializeMobileInspector();
  initializeNewChat();
  initializeDashboardSearch();
  syncMobileDrawerAccessibility();
};

document.addEventListener("DOMContentLoaded", initializeDashboard);

if (typeof window.requestIdleCallback === "function") {
  window.requestIdleCallback(hydrateDashboardIcons);
} else {
  window.setTimeout(hydrateDashboardIcons, 0);
}
