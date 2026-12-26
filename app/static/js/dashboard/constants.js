// The parts of the page that the modules look for, and how long to wait.

export const SELECTORS = {
  conversation: "#dashboard-conversation",
  profileMenu: "[data-profile-menu]",
  profileMenuTrigger:
    "[data-profile-menu-trigger]",
  profileMenuPopover:
    "[data-profile-menu-popover]",
  locationLabel: "[data-current-location-label]",
  locationSelector: "[data-location-selector]",
  locationPanel: "[data-location-panel]",
  currentLocationButton:
    "[data-current-location-button]",
  locationAutocomplete:
    "[data-location-autocomplete]",
  locationStatus: "[data-location-status]",
  filterChip: "[data-filter]",
  recommendationCard: "[data-recommendation-card]",
  recommendationList: ".recommendation-list",
  mapContainer: "[data-map-container]",
  mapState: "[data-map-state]",
  placeSaveButton: "[data-place-save-button]",
  sidebarShell: "#dashboard-shell",
  dashboardSidebar: "#dashboard-sidebar",
  dashboardInspector: "#dashboard-inspector",
  sidebarToggle: "[data-sidebar-toggle]",
  sidebarToggleIcon: "[data-sidebar-toggle-icon]",
  mobileSidebarToggle: "[data-mobile-sidebar-toggle]",
  sidebarBackdrop: "[data-sidebar-backdrop]",
  inspectorTab: "[data-inspector-tab]",
  inspectorPanel: "[data-inspector-panel]",
  placeResult: "[data-place-result]",
  inspectorResultsList: ".inspector-results-list",
  mobileInspectorToggle: "[data-mobile-inspector-toggle]",
  mobileInspectorClose: "[data-mobile-inspector-close]",
  inspectorBackdrop: "[data-inspector-backdrop]",
  searchForm: "#dashboard-search-form",
  searchInput: "#dashboard-query",
  searchSubmit: "#dashboard-search-submit",
  newChatButton: "[data-new-chat-button]",
  searchStatus: "#dashboard-search-status",
  searchProgress: ".search-progress",
  searchProgressTitle: "#search-progress-title",
  searchProgressStatus: ".search-progress-status",
  searchProgressItems: ".search-progress-list li",
  resultsState: "#dashboard-results-state",
  resultsStateTitle: "[data-results-state-title]",
  resultsStateMessage: "[data-results-state-message]",
  placeHero: "[data-place-hero]",
  placeGallery: "[data-place-gallery]",
  placePhotoAttribution:
    "[data-place-photo-attribution]",
  placeDirectionsAction:
    "[data-place-directions-action]",
  placeCallAction:
    "[data-place-call-action]",
  placeWebsiteAction:
    "[data-place-website-action]",
  dashboardView: "[data-dashboard-view]",
  dashboardNavigation:
    "[data-dashboard-navigation]",
  savedPlacesList:
    "[data-saved-places-list]",
  savedPlacesEmpty:
    "[data-saved-places-empty]",
  savedPlacesExplore:
    "[data-saved-places-explore]",
  discoveryLocation:
    "[data-discovery-location]",
  discoveryMoodGrid:
    "[data-discovery-mood-grid]",
  discoveryQuery:
    "[data-discovery-query]",
  studentDealsView:
    '[data-dashboard-view="deals"]',
  studentDealsGrid:
    "[data-student-deals-grid]",
  studentDealsState:
    "[data-student-deals-state]",
  studentDealsStateTitle:
    "[data-student-deals-state-title]",
  studentDealsStateMessage:
    "[data-student-deals-state-message]",
  studentDealsCount:
    "[data-student-deals-count]",
  studentDealsSearch:
    "[data-student-deals-search]",
  studentDealFilter:
    "[data-student-deal-filter]",
  openDealSubmission:
    "[data-open-deal-submission]",
  closeDealSubmission:
    "[data-close-deal-submission]",
  dealSubmissionOverlay:
    "[data-deal-submission-overlay]",
  dealSubmissionForm:
    "[data-deal-submission-form]",
  dealSubmissionFeedback:
    "[data-deal-submission-feedback]",
  dealSubmissionSubmit:
    "[data-deal-submission-submit]",
  dealSubmitLabel:
    "[data-deal-submit-label]",
  openDealReview:
    "[data-open-deal-review]",
  closeDealReview:
    "[data-close-deal-review]",
  dealReviewOverlay:
    "[data-deal-review-overlay]",
  dealReviewList:
    "[data-deal-review-list]",
  dealReviewState:
    "[data-deal-review-state]",
  dealReviewStateTitle:
    "[data-deal-review-state-title]",
  dealReviewStateMessage:
    "[data-deal-review-state-message]",
  dealReviewCount:
    "[data-deal-review-count]",
};

export const SEARCH_TIMEOUT_MILLISECONDS = 30000;
