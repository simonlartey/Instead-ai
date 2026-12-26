// Remembers that the personal workspace is open, for the next sign-in.

const remember = () =>
  fetch("/api/v1/me/workspace", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ business_id: null }),
    keepalive: true,
  }).catch(() => {
    // Only the next start is another one. Nothing here depends on it.
  });

export const initializeWorkspace = () => {
  // Only people of a business have a second one.
  if (!document.querySelector("[data-workspaces]")) {
    return;
  }

  void remember();
  // "Back" can show the page again without loading it.
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      void remember();
    }
  });
};
