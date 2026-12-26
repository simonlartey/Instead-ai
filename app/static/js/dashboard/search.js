// The search form, follow-ups and "New chat".

import { SEARCH_TIMEOUT_MILLISECONDS, SELECTORS } from "./constants.js";
import {
  appendConversationMessage,
  buildSearchResultMessage,
  initializeConversation,
  updateConversationMessage,
} from "./conversation.js";
import {
  buildActiveSearchFilters,
  buildFilterSignature,
  normalizeFilterStatus,
  renderFilteredSearchResults,
  resetResultFilters,
  syncResultFilters,
} from "./filters.js";
import { showSearchFeedback } from "./requests.js";
import {
  applySearchResults,
  clearSearchResults,
  hideResultsState,
  setSearchErrorState,
  setSearchLoadingState,
  setSearchProgressItemsState,
  showResultsState,
} from "./results.js";
import { continueSearchConversation, searchPlaces } from "./search-api.js";
import { searchState } from "./search-state.js";
import { setDashboardView } from "./views.js";

export const resetSearchComposer = () => {
  const input = document.querySelector(
    SELECTORS.searchInput
  );

  const submitButton = document.querySelector(
    SELECTORS.searchSubmit
  );

  if (input) {
    input.disabled = false;
    input.value = "";
  }

  if (submitButton) {
    submitButton.disabled = true;
  }
};

const applyContinuationSearchResponse = (
  response,
  status
) => {
  const action =
    typeof response.action === "string"
      ? response.action
      : "";

  const updatesSearchResults =
    action === "run_new_search" ||
    action === "refine_results";

  if (!updatesSearchResults) {
    status.textContent =
      action === "clarify"
        ? "More information is needed."
        : "Conversation continued.";

    return;
  }

  if (
    typeof response.session_id === "string" &&
    response.session_id
  ) {
    searchState.sessionId =
      response.session_id;
  }

  if (
    typeof response.query === "string" &&
    response.query.trim()
  ) {
    searchState.query =
      response.query.trim();
  }

  syncResultFilters(response.filters);

  searchState.places =
    Array.isArray(response.results)
      ? [...response.results]
      : [];

  searchState.filterStatus =
    normalizeFilterStatus(
      response.filter_status
    );

  if (searchState.places.length === 0) {
    applySearchResults([]);

    showResultsState({
      title:
        searchState.filterStatus?.title ||
        "No matching places found",
      message:
        searchState.filterStatus?.message ||
        (
          "Try changing your wording or " +
          "broadening your search."
        ),
    });

    status.textContent =
      "Search complete. No matching places found.";

    return;
  }

  hideResultsState();
  renderFilteredSearchResults();

  const resultCount =
    Number.isInteger(response.result_count)
      ? response.result_count
      : searchState.places.length;

  status.textContent =
    action === "refine_results"
      ? (
          `Results refined. Found ` +
          `${resultCount} results.`
        )
      : (
          `New search complete. Found ` +
          `${resultCount} results.`
        );
};

export const initializeDashboardSearch = () => {
  const form = document.querySelector(
    SELECTORS.searchForm
  );

  const input = document.querySelector(
    SELECTORS.searchInput
  );

  const submitButton = document.querySelector(
    SELECTORS.searchSubmit
  );

  const status = document.querySelector(
    SELECTORS.searchStatus
  );

  if (!form || !input || !submitButton || !status) {
    return;
  }

  const updateSubmitState = () => {
    submitButton.disabled =
      input.value.trim().length === 0;
  };

  input.addEventListener("input", updateSubmitState);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const query = input.value.trim();

    if (!query) {
      status.textContent =
        "Please enter a search query.";
      updateSubmitState();
      input.focus();
      return;
    }

    const requestId = ++searchState.requestId;
    const isFollowUp =
      typeof searchState.sessionId === "string" &&
      searchState.sessionId.length > 0;

    appendConversationMessage({
      role: "user",
      text: query,
    });

    const pendingAssistantMessage =
      appendConversationMessage({
        role: "assistant",
        text: isFollowUp
          ? "Reviewing your current results..."
          : "Searching for local places...",
        pending: true,
      });

    input.value = "";

    input.disabled = true;
    submitButton.disabled = true;

    if (isFollowUp) {
      status.textContent =
        "Continuing the current conversation.";
    } else {
      void showSearchFeedback(null);
      searchState.query = query;
      searchState.filterSignature =
        buildFilterSignature(
          buildActiveSearchFilters()
        );

      setSearchLoadingState(true);
      hideResultsState();

      status.textContent =
        "Searching for local businesses.";
    }

    let searchFailed = false;

    const controller = new AbortController();
    const timeoutId = window.setTimeout(
      () => controller.abort(),
      SEARCH_TIMEOUT_MILLISECONDS
    );

    try {
      if (isFollowUp) {
        const continuationResponse =
          await continueSearchConversation(
            searchState.sessionId,
            query,
            {
              signal: controller.signal,
            }
          );

        if (requestId !== searchState.requestId) {
          return;
        }

        const assistantResponse =
          typeof continuationResponse.response ===
            "string"
            ? continuationResponse.response.trim()
            : "";

        updateConversationMessage(
          pendingAssistantMessage,
          assistantResponse ||
            "I updated the conversation."
        );

        applyContinuationSearchResponse(
          continuationResponse,
          status
        );

        return;
      }

      const searchResponse = await searchPlaces(query, {
        signal: controller.signal,
        filters: buildActiveSearchFilters(),
      });

      if (requestId !== searchState.requestId) {
        return;
      }

      searchState.sessionId =
        typeof searchResponse.search_id === "string"
          ? searchResponse.search_id
          : null;

      searchState.filterStatus =
        normalizeFilterStatus(
          searchResponse.filter_status
        );

      if (searchResponse.results.length === 0) {
        const emptyFilterStatus =
          searchState.filterStatus;

        clearSearchResults();
        searchState.filterStatus =
          emptyFilterStatus;

        updateConversationMessage(
          pendingAssistantMessage,
          "I couldn’t find matching places for that request. " +
            "Try changing the wording or broadening your search."
        );

        showResultsState({
          title:
            searchState.filterStatus?.title ||
            "No matching places found",
          message:
            searchState.filterStatus?.message ||
            (
              "Try changing your wording, increasing " +
              "the distance, or removing one preference."
            ),
        });

        status.textContent =
          "Search complete. No matching places found.";

        return;
      }

      status.textContent =
        `Search complete. Found ` +
        `${searchResponse.result_count} results.`;

      searchState.places = [
        ...searchResponse.results,
      ];

      searchState.filterStatus =
        normalizeFilterStatus(
          searchResponse.filter_status
        );

      renderFilteredSearchResults();

      const assistantResponse =
        typeof searchResponse.assistant_response === "string"
          ? searchResponse.assistant_response.trim()
          : "";

      updateConversationMessage(
        pendingAssistantMessage,
        assistantResponse ||
          buildSearchResultMessage(
            query,
            searchResponse.result_count
          )
      );

      console.log(
        "Instead search response:",
        searchResponse
      );
    } catch (error) {
      if (requestId !== searchState.requestId) {
        return;
      }

      if (!isFollowUp) {
        clearSearchResults();
      }

      searchFailed = true;

      if (
        isFollowUp &&
        error instanceof Error &&
        error.status === 404
      ) {
        searchState.sessionId = null;
      }

      const requestTimedOut =
        error instanceof Error &&
        error.name === "AbortError";

      const message = requestTimedOut
        ? "The search took too long. Please try again."
        : error instanceof Error
        ? error.message
        : "Instead could not complete your search.";

      status.textContent = message;

      updateConversationMessage(
        pendingAssistantMessage,
        requestTimedOut
          ? isFollowUp
            ? "The follow-up took too long. Please try again."
            : "The local search took too long. Please try again."
          : isFollowUp
          ? error?.status === 503
            ? message
            : "I couldn’t continue this conversation right now. " +
              "Please try again."
          : "I couldn’t load local recommendations right now. " +
            "Please try again."
      );

      if (!isFollowUp) {
        showResultsState({
          title: "We could not complete your search",
          message,
          isError: true,
        });
      }

      console.error("Instead search failed:", error);
    } finally {
      window.clearTimeout(timeoutId);

      if (requestId !== searchState.requestId) {
        return;
      }

      if (!searchFailed) {
        void showSearchFeedback(searchState.sessionId);
      }

      if (!isFollowUp) {
        if (searchFailed) {
          setSearchErrorState();
        } else {
          setSearchLoadingState(false);
        }
      }
      input.disabled = false;
      updateSubmitState();
      input.focus();
    }
  });

  updateSubmitState();
};

export const initializeNewChat = () => {
  const button = document.querySelector(
    SELECTORS.newChatButton
  );

  const conversation = document.querySelector(
    SELECTORS.conversation
  );

  if (!button || !conversation) {
    return;
  }

  button.addEventListener("click", () => {
    setDashboardView("explore");

    searchState.sessionId = null;
    searchState.query = null;
    searchState.filterStatus = null;
    searchState.filterSignature = "";
    resetResultFilters();
    searchState.requestId += 1;

    clearSearchResults();
    void showSearchFeedback(null);
    conversation.replaceChildren();

    initializeConversation();
    setSearchProgressItemsState("ready");

    const status = document.querySelector(
      SELECTORS.searchStatus
    );

    if (status) {
      status.textContent =
        "Ready for a new local search.";
    }

    resetSearchComposer();

    document
      .querySelector(SELECTORS.searchInput)
      ?.focus();
  });
};
