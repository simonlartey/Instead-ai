// What the search form, the filters and "New chat" share.

// What the latest search found. The form, the filters and "New chat" share it.
export const searchState = {
  places: [],
  filterStatus: null,
  query: null,
  filterSignature: "",
  // Goes up with each search, so that a late answer is not used.
  requestId: 0,
  sessionId: null,
};
